"""Minimal stdlib-only Turso Hrana HTTP v2 client compatible with sqlite3 usage."""

import base64
import json
import sqlite3
import urllib.error
import urllib.request

_DML_KEYWORDS = frozenset({"INSERT", "UPDATE", "DELETE", "REPLACE"})
_END_TX_KEYWORDS = frozenset({"COMMIT", "END", "ROLLBACK"})


def _normalize_url(url: str) -> str:
    cleaned = url.strip()
    if cleaned.startswith("libsql://"):
        cleaned = "https://" + cleaned[len("libsql://"):]
    cleaned = cleaned.rstrip("/")
    if cleaned.endswith("/v2/pipeline"):
        cleaned = cleaned[:-len("/v2/pipeline")].rstrip("/")
    return cleaned


def _first_keyword(sql: str) -> str:
    parts = sql.lstrip().split(None, 1)
    return parts[0].upper() if parts else ""


def _encode_value(value):
    if value is None:
        return {"type": "null"}
    if isinstance(value, bool):
        return {"type": "integer", "value": "1" if value else "0"}
    if isinstance(value, int):
        return {"type": "integer", "value": str(value)}
    if isinstance(value, float):
        return {"type": "float", "value": value}
    if isinstance(value, (bytes, bytearray, memoryview)):
        return {
            "type": "blob",
            "base64": base64.b64encode(bytes(value)).decode("ascii"),
        }
    if isinstance(value, str):
        return {"type": "text", "value": value}
    raise sqlite3.InterfaceError(f"Unsupported parameter type: {type(value).__name__}")


def _decode_value(cell):
    value_type = cell["type"]
    if value_type == "null":
        return None
    if value_type == "integer":
        return int(cell["value"])
    if value_type == "float":
        return float(cell["value"])
    if value_type == "text":
        return cell["value"]
    if value_type == "blob":
        return base64.b64decode(cell["base64"])
    raise sqlite3.OperationalError(f"Unsupported Turso value type: {value_type}")


def _execute_request(sql: str, parameters=()):
    stmt = {"sql": sql}
    if parameters:
        stmt["args"] = [_encode_value(value) for value in parameters]
    return {"type": "execute", "stmt": stmt}


def _raise_sql_error(item):
    err = item.get("error") or {}
    message = err.get("message") or str(err)
    lower = message.lower()
    if "constraint failed" in lower or "unique" in lower or "foreign key" in lower:
        raise sqlite3.IntegrityError(message)
    raise sqlite3.OperationalError(message)


class _TursoRow:
    """Row wrapper matching sqlite3.Row name, index, and dict(row) semantics."""

    def __init__(self, cols, values):
        self._cols = tuple(cols)
        self._values = tuple(values)
        self._index = {name: i for i, name in enumerate(self._cols)}
        self._lower_index = {}
        for i, name in enumerate(self._cols):
            self._lower_index.setdefault(name.lower(), i)

    def keys(self):
        return list(self._cols)

    def __len__(self):
        return len(self._values)

    def __iter__(self):
        return iter(self._values)

    def __getitem__(self, key):
        if isinstance(key, (int, slice)):
            return self._values[key]
        if isinstance(key, str):
            idx = self._index.get(key)
            if idx is None:
                idx = self._lower_index.get(key.lower())
            if idx is not None:
                return self._values[idx]
            raise KeyError(key)
        raise TypeError(f"Row indices must be integers, slices, or strings, not {type(key).__name__}")

    def __repr__(self):
        return repr(dict(self))


class _TursoCursor:
    def __init__(self, rows, lastrowid, rowcount):
        self.rows = list(rows)
        self._pos = 0
        self.lastrowid = lastrowid
        self.rowcount = rowcount

    def fetchone(self):
        if self._pos >= len(self.rows):
            return None
        row = self.rows[self._pos]
        self._pos += 1
        return row

    def fetchall(self):
        rows = self.rows[self._pos:]
        self._pos = len(self.rows)
        return rows

    def __iter__(self):
        while self._pos < len(self.rows):
            row = self.rows[self._pos]
            self._pos += 1
            yield row


def _parse_execute_result(item):
    result = item["response"]["result"]
    cols = [col["name"] for col in result.get("cols", [])]
    rows = [
        _TursoRow(cols, [_decode_value(cell) for cell in raw_row])
        for raw_row in result.get("rows", [])
    ]
    raw_rowid = result.get("last_insert_rowid")
    lastrowid = int(raw_rowid) if raw_rowid is not None else None
    rowcount = int(result.get("affected_row_count", 0))
    return rows, lastrowid, rowcount


class TursoConnection:
    # shortcut: each get_db_connection() opens a new HTTP stream; pool or batch startup DDL when optimizing Vercel cold starts.

    def __init__(self, url: str, auth_token: str, timeout: float = 15.0):
        self._base_url = _normalize_url(url)
        self._auth_token = auth_token.strip()
        self._timeout = timeout
        self._baton = None
        self._fk_enabled = False
        self._in_tx = False

    def _send(self, requests):
        payload = json.dumps({"baton": self._baton, "requests": requests}).encode("utf-8")
        req = urllib.request.Request(
            f"{self._base_url}/v2/pipeline",
            data=payload,
            headers={
                "Authorization": f"Bearer {self._auth_token}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as response:
                data = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace").strip()
            raise sqlite3.OperationalError(f"Turso HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise sqlite3.OperationalError(f"Turso connection error: {exc.reason}") from exc

        self._baton = data.get("baton")
        base_url = data.get("base_url")
        if base_url:
            self._base_url = _normalize_url(base_url)
        return data.get("results", [])

    def execute(self, sql: str, parameters=()):
        requests = []
        fk_idx = None
        begin_idx = None

        if not self._fk_enabled:
            requests.append(_execute_request("PRAGMA foreign_keys = ON"))
            fk_idx = len(requests) - 1

        keyword = _first_keyword(sql)
        if keyword in _DML_KEYWORDS and not self._in_tx:
            requests.append(_execute_request("BEGIN"))
            begin_idx = len(requests) - 1

        requests.append(_execute_request(sql, parameters))
        stmt_idx = len(requests) - 1

        results = self._send(requests)
        if fk_idx is not None:
            if results[fk_idx].get("type") == "error":
                _raise_sql_error(results[fk_idx])
            self._fk_enabled = True
        if begin_idx is not None:
            if results[begin_idx].get("type") == "error":
                _raise_sql_error(results[begin_idx])
            self._in_tx = True

        item = results[stmt_idx]
        if item.get("type") == "error":
            _raise_sql_error(item)

        if keyword == "BEGIN":
            self._in_tx = True
        elif keyword in _END_TX_KEYWORDS:
            self._in_tx = False

        rows, lastrowid, rowcount = _parse_execute_result(item)
        return _TursoCursor(rows, lastrowid, rowcount)

    def executemany(self, sql: str, seq_of_params):
        param_rows = list(seq_of_params)
        if not param_rows:
            return _TursoCursor([], None, 0)

        requests = []
        fk_idx = None
        begin_idx = None

        if not self._fk_enabled:
            requests.append(_execute_request("PRAGMA foreign_keys = ON"))
            fk_idx = len(requests) - 1

        if _first_keyword(sql) in _DML_KEYWORDS and not self._in_tx:
            requests.append(_execute_request("BEGIN"))
            begin_idx = len(requests) - 1

        first_stmt_idx = len(requests)
        for params in param_rows:
            requests.append(_execute_request(sql, params))

        results = self._send(requests)
        if fk_idx is not None:
            if results[fk_idx].get("type") == "error":
                _raise_sql_error(results[fk_idx])
            self._fk_enabled = True
        if begin_idx is not None:
            if results[begin_idx].get("type") == "error":
                _raise_sql_error(results[begin_idx])
            self._in_tx = True

        lastrowid = None
        total_rowcount = 0
        for item in results[first_stmt_idx:]:
            if item.get("type") == "error":
                _raise_sql_error(item)
            _, item_rowid, item_rowcount = _parse_execute_result(item)
            if item_rowid is not None:
                lastrowid = item_rowid
            total_rowcount += item_rowcount
        return _TursoCursor([], lastrowid, total_rowcount)

    def commit(self):
        if self._in_tx:
            results = self._send([_execute_request("COMMIT")])
            if results and results[0].get("type") == "error":
                _raise_sql_error(results[0])
            self._in_tx = False

    def rollback(self):
        if self._in_tx:
            results = self._send([_execute_request("ROLLBACK")])
            if results and results[0].get("type") == "error":
                _raise_sql_error(results[0])
            self._in_tx = False

    def close(self):
        if self._baton is not None:
            requests = []
            if self._in_tx:
                requests.append(_execute_request("ROLLBACK"))
            requests.append({"type": "close"})
            try:
                self._send(requests)
            except Exception:
                pass
        self._baton = None
        self._in_tx = False
        self._fk_enabled = False

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type is not None:
            self.rollback()
        else:
            self.commit()
        return False


def connect(url: str, auth_token: str, timeout: float = 15.0) -> TursoConnection:
    return TursoConnection(url, auth_token, timeout=timeout)
