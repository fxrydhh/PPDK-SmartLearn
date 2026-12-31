import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import seed_demo
from authentication.auth import authenticate_user
from database import db, turso


class _FakeHTTPResponse:
    def __init__(self, body: dict):
        self._raw = json.dumps(body).encode("utf-8")

    def read(self):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def _ok_result(cols=(), rows=(), affected_row_count=0, last_insert_rowid=None):
    return {
        "type": "ok",
        "response": {
            "type": "execute",
            "result": {
                "cols": [{"name": name} for name in cols],
                "rows": rows,
                "affected_row_count": affected_row_count,
                "last_insert_rowid": last_insert_rowid,
            },
        },
    }


class TursoAdapterTests(unittest.TestCase):
    def test_encode_decode_row_and_cursor_semantics(self):
        calls = []

        def fake_urlopen(req, timeout=15.0):
            body = json.loads(req.data.decode("utf-8"))
            calls.append((req.full_url, req.get_header("Authorization"), body))
            return _FakeHTTPResponse({
                "baton": "b1",
                "base_url": "https://node1.turso.io/",
                "results": [
                    _ok_result(),  # PRAGMA foreign_keys = ON
                    _ok_result(
                        cols=["id", "name", "ratio", "flag", "raw", "note"],
                        rows=[[
                            {"type": "integer", "value": "42"},
                            {"type": "text", "value": "ali"},
                            {"type": "float", "value": 1.5},
                            {"type": "integer", "value": "1"},
                            {"type": "blob", "base64": "AQID"},
                            {"type": "null"},
                        ]],
                        affected_row_count=1,
                        last_insert_rowid="42",
                    ),
                ],
            })

        with patch.object(turso.urllib.request, "urlopen", side_effect=fake_urlopen):
            conn = turso.connect("libsql://my-db.turso.io/", "tok-123")
            cur = conn.execute(
                "SELECT id, name, ratio, flag, raw, note FROM t WHERE id=? AND flag=? AND ratio=? AND raw=? AND note IS ?",
                (42, True, 1.5, b"\x01\x02\x03", None),
            )
            self.assertEqual(cur.lastrowid, 42)
            self.assertEqual(cur.rowcount, 1)
            row = cur.fetchone()
            self.assertIsNone(cur.fetchone())
            self.assertEqual(row["id"], 42)
            self.assertEqual(row["ID"], 42)
            self.assertEqual(row[1], "ali")
            self.assertEqual(dict(row), {
                "id": 42,
                "name": "ali",
                "ratio": 1.5,
                "flag": 1,
                "raw": b"\x01\x02\x03",
                "note": None,
            })

            # Verify URL normalization, auth header, and Hrana tagged args.
            url, auth, body = calls[0]
            self.assertEqual(url, "https://my-db.turso.io/v2/pipeline")
            self.assertEqual(auth, "Bearer tok-123")
            self.assertEqual(body["requests"][0]["stmt"]["sql"], "PRAGMA foreign_keys = ON")
            self.assertEqual(
                body["requests"][1]["stmt"]["args"],
                [
                    {"type": "integer", "value": "42"},
                    {"type": "integer", "value": "1"},
                    {"type": "float", "value": 1.5},
                    {"type": "blob", "base64": "AQID"},
                    {"type": "null"},
                ],
            )
            conn.close()

    def test_transactions_sticky_routing_executemany_and_close(self):
        calls = []

        def fake_urlopen(req, timeout=15.0):
            body = json.loads(req.data.decode("utf-8"))
            calls.append((req.full_url, body))
            if body["requests"][-1]["type"] == "close":
                return _FakeHTTPResponse({"baton": None, "results": [{"type": "ok"}] * len(body["requests"])})
            return _FakeHTTPResponse({
                "baton": f"baton-{len(calls)}",
                "base_url": "https://sticky.turso.io",
                "results": [
                    _ok_result(affected_row_count=1, last_insert_rowid="7")
                    for _ in body["requests"]
                ],
            })

        with patch.object(turso.urllib.request, "urlopen", side_effect=fake_urlopen):
            with closing(turso.connect("libsql://db.turso.io", "tok")) as conn:
                with conn:
                    conn.execute("INSERT INTO users(username) VALUES (?)", ("a",))
                # Rollback path on exception inside transaction.
                with self.assertRaises(RuntimeError):
                    with conn:
                        conn.execute("BEGIN IMMEDIATE")
                        conn.execute("INSERT INTO users(username) VALUES (?)", ("b",))
                        raise RuntimeError("boom")
                # executemany batches in a single pipeline request.
                cur = conn.executemany("INSERT INTO users(username) VALUES (?)", [("c",), ("d",)])
                self.assertEqual(cur.rowcount, 2)
                self.assertEqual(cur.lastrowid, 7)

        # Call 0: PRAGMA foreign_keys = ON, BEGIN, INSERT
        self.assertEqual(
            [r["stmt"]["sql"] for r in calls[0][1]["requests"]],
            ["PRAGMA foreign_keys = ON", "BEGIN", "INSERT INTO users(username) VALUES (?)"],
        )
        # Call 1: COMMIT uses sticky base_url and baton from call 0.
        self.assertEqual(calls[1][0], "https://sticky.turso.io/v2/pipeline")
        self.assertEqual(calls[1][1]["baton"], "baton-1")
        self.assertEqual(calls[1][1]["requests"][0]["stmt"]["sql"], "COMMIT")
        # Call 2: explicit BEGIN IMMEDIATE
        self.assertEqual(calls[2][1]["requests"][0]["stmt"]["sql"], "BEGIN IMMEDIATE")
        # Call 4: ROLLBACK after exception
        self.assertEqual(calls[4][1]["requests"][0]["stmt"]["sql"], "ROLLBACK")
        # Call 5: executemany batches BEGIN + 2 inserts
        self.assertEqual(
            [r["stmt"]["sql"] for r in calls[5][1]["requests"]],
            ["BEGIN", "INSERT INTO users(username) VALUES (?)", "INSERT INTO users(username) VALUES (?)"],
        )
        # Call 6: close rolls back uncommitted tx and sends close.
        self.assertEqual(calls[6][1]["requests"][0]["stmt"]["sql"], "ROLLBACK")
        self.assertEqual(calls[6][1]["requests"][1], {"type": "close"})

    def test_unique_constraint_raises_integrity_error(self):
        def fake_urlopen(req, timeout=15.0):
            return _FakeHTTPResponse({
                "baton": "b1",
                "results": [
                    _ok_result(),  # PRAGMA
                    _ok_result(),  # BEGIN
                    {"type": "error", "error": {"message": "UNIQUE constraint failed: users.username"}},
                ],
            })

        with patch.object(turso.urllib.request, "urlopen", side_effect=fake_urlopen):
            conn = turso.connect("libsql://db.turso.io", "tok")
            with self.assertRaises(sqlite3.IntegrityError) as ctx:
                conn.execute("INSERT INTO users(username) VALUES (?)", ("dup",))
            self.assertIn("UNIQUE constraint failed", str(ctx.exception))
            self.assertTrue(conn._in_tx)

    def test_test_isolation_guard_keeps_patched_sqlite_local(self):
        with tempfile.TemporaryDirectory() as directory:
            env = {
                "TURSO_DATABASE_URL": "libsql://live.turso.io",
                "TURSO_AUTH_TOKEN": "live-token",
            }
            with (
                patch.dict(os.environ, env, clear=False),
                patch.object(db, "DATABASE_PATH", Path(directory) / "isolated.db"),
                patch.object(turso, "connect", side_effect=AssertionError("Must not call Turso")),
            ):
                self.assertFalse(db.is_turso_enabled())
                with closing(db.get_db_connection()) as conn:
                    self.assertIsInstance(conn, sqlite3.Connection)

    def test_load_dotenv_respects_existing_env(self):
        with tempfile.TemporaryDirectory() as directory:
            env_file = Path(directory) / ".env"
            env_file.write_text(
                '# comment\n'
                'TEST_TURSO_URL="libsql://from-file.turso.io"\n'
                "TEST_TURSO_TOKEN='secret-token'\n"
                "TEST_EXISTING=from-file\n",
                encoding="utf-8",
            )
            with patch.dict(os.environ, {"TEST_EXISTING": "already-set"}, clear=False):
                os.environ.pop("TEST_TURSO_URL", None)
                os.environ.pop("TEST_TURSO_TOKEN", None)
                db._load_dotenv(env_file)
                self.assertEqual(os.environ["TEST_TURSO_URL"], "libsql://from-file.turso.io")
                self.assertEqual(os.environ["TEST_TURSO_TOKEN"], "secret-token")
                self.assertEqual(os.environ["TEST_EXISTING"], "already-set")

    def test_seed_demo_counts_links_login_and_idempotency(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(db, "DATABASE_PATH", Path(directory) / "seed.db"):
                first = seed_demo.seed_demo("TestPass123!")
                self.assertEqual(first["teachers"], 3)
                self.assertEqual(first["children"], 21)
                self.assertEqual(first["links"], 21)
                self.assertEqual(first["created_users"], 25)
                self.assertEqual(first["created_links"], 21)

                with closing(db.get_db_connection()) as conn:
                    roles = {
                        row["role"]: row["cnt"]
                        for row in conn.execute("SELECT role, COUNT(*) AS cnt FROM users GROUP BY role")
                    }
                    self.assertEqual(roles, {"Administrator": 1, "Teacher": 3, "Child": 21})

                    per_teacher = [
                        (row["username"], row["cnt"])
                        for row in conn.execute("""
                            SELECT t.username, COUNT(m.child_id) AS cnt
                            FROM users t
                            LEFT JOIN teacher_children m ON m.teacher_id = t.id
                            WHERE t.role = 'Teacher'
                            GROUP BY t.id
                            ORDER BY t.username
                        """)
                    ]
                    self.assertEqual(per_teacher, [("Cikgu Aisyah", 7), ("Cikgu Mei", 7), ("Cikgu Priya", 7)])

                    prefs_count = conn.execute(
                        "SELECT COUNT(*) AS cnt FROM accessibility_preferences"
                    ).fetchone()["cnt"]
                    self.assertEqual(prefs_count, 21)

                self.assertIsNotNone(authenticate_user("admin", "TestPass123!"))
                self.assertIsNotNone(authenticate_user("Cikgu Mei", "TestPass123!"))
                self.assertIsNotNone(authenticate_user("Zara", "TestPass123!"))

                second = seed_demo.seed_demo("DifferentPass!")
                self.assertEqual(second["created_users"], 0)
                self.assertEqual(second["created_links"], 0)
                self.assertIsNotNone(authenticate_user("admin", "TestPass123!"))


class VercelConfigTests(unittest.TestCase):
    def test_vercel_requires_secret_key(self):
        from flask import Flask
        from app import configure_app

        with patch.dict(os.environ, {"VERCEL": "1", "FLASK_SECRET_KEY": ""}, clear=False):
            with self.assertRaises(RuntimeError) as ctx:
                configure_app(Flask(__name__))
            self.assertIn("FLASK_SECRET_KEY", str(ctx.exception))

    def test_vercel_requires_turso_credentials(self):
        from flask import Flask
        from app import configure_app

        env = {
            "VERCEL": "1",
            "FLASK_SECRET_KEY": "prod-secret",
            "TURSO_DATABASE_URL": "",
            "TURSO_AUTH_TOKEN": "",
        }
        with patch.dict(os.environ, env, clear=False):
            with self.assertRaises(RuntimeError) as ctx:
                configure_app(Flask(__name__))
            self.assertIn("TURSO_DATABASE_URL", str(ctx.exception))

    def test_vercel_sets_secure_cookie_and_secret(self):
        from flask import Flask
        from app import configure_app

        env = {
            "VERCEL": "1",
            "FLASK_SECRET_KEY": "prod-secret",
            "TURSO_DATABASE_URL": "libsql://prod.turso.io",
            "TURSO_AUTH_TOKEN": "prod-token",
        }
        flask_app = Flask(__name__)
        with (
            patch.dict(os.environ, env, clear=False),
            patch.object(db, "DATABASE_PATH", db._DEFAULT_DATABASE_PATH),
        ):
            self.assertTrue(configure_app(flask_app))
        self.assertEqual(flask_app.secret_key, "prod-secret")
        self.assertTrue(flask_app.config["SESSION_COOKIE_SECURE"])
        self.assertTrue(flask_app.config["SESSION_COOKIE_HTTPONLY"])
        self.assertEqual(flask_app.config["SESSION_COOKIE_SAMESITE"], "Lax")
