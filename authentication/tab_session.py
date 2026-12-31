"""Per-tab Flask session slots (?tab=<id>) stored inside the signed cookie."""

import re
from secrets import token_hex

from flask import g
from flask.sessions import SecureCookieSession, SecureCookieSessionInterface

TAB_ID_RE = re.compile(r"^[A-Za-z0-9_-]{4,16}$")
SLOTS_KEY = "_t"
MAX_TAB_SLOTS = 6


def extract_tab_id(request) -> str | None:
    candidate = request.args.get("tab") or request.headers.get("X-Tab-Id")
    if (
        not candidate
        and request.method == "POST"
        and request.mimetype in ("application/x-www-form-urlencoded", "multipart/form-data")
    ):
        candidate = request.form.get("tab")
    if candidate and TAB_ID_RE.fullmatch(candidate):
        return candidate
    return None


def current_or_new_tab_id() -> str:
    return getattr(g, "tab_id", None) or token_hex(4)


class _TabSession(SecureCookieSession):
    def __init__(self, initial=None, *, tab_id=None, envelope=None):
        super().__init__(initial)
        self._tab_id = tab_id
        self._envelope = envelope if isinstance(envelope, dict) else {}


class TabSessionInterface(SecureCookieSessionInterface):
    # shortcut: capped at 6 tab slots in the signed cookie; move to server-side sessions if more concurrent tabs per browser are needed.

    def open_session(self, app, request):
        serializer = self.get_signing_serializer(app)
        if serializer is None:
            return None

        val = request.cookies.get(self.get_cookie_name(app))
        envelope = {}
        if val:
            max_age = int(app.permanent_session_lifetime.total_seconds())
            try:
                loaded = serializer.loads(val, max_age=max_age)
                if isinstance(loaded, dict):
                    envelope = loaded
            except Exception:
                envelope = {}

        tab_id = extract_tab_id(request)
        g.tab_id = tab_id

        if tab_id:
            raw_slots = envelope.get(SLOTS_KEY)
            slot_data = {}
            if isinstance(raw_slots, list):
                for entry in raw_slots:
                    if isinstance(entry, list) and len(entry) == 2 and entry[0] == tab_id and isinstance(entry[1], dict):
                        slot_data = entry[1]
                        break
            return _TabSession(slot_data, tab_id=tab_id, envelope=envelope)

        default_data = {k: v for k, v in envelope.items() if k != SLOTS_KEY}
        return _TabSession(default_data, tab_id=None, envelope=envelope)

    def save_session(self, app, session, response):
        if not session.modified and not self.should_set_cookie(app, session):
            if session.accessed:
                response.vary.add("Cookie")
            return

        prev_envelope = getattr(session, "_envelope", {})
        if not isinstance(prev_envelope, dict):
            prev_envelope = {}
        prev_slots = prev_envelope.get(SLOTS_KEY)
        # Store slots as a list so LRU order survives JSON key sorting.
        slots = [
            entry for entry in (prev_slots if isinstance(prev_slots, list) else [])
            if isinstance(entry, list) and len(entry) == 2 and isinstance(entry[1], dict)
        ]

        tab_id = getattr(session, "_tab_id", None)
        current = {k: v for k, v in dict(session).items() if k != SLOTS_KEY}

        if tab_id:
            envelope = dict(prev_envelope)
            slots = [entry for entry in slots if entry[0] != tab_id]
            if current:
                slots.append([tab_id, current])
                slots = slots[-MAX_TAB_SLOTS:]
            if slots:
                envelope[SLOTS_KEY] = slots
            else:
                envelope.pop(SLOTS_KEY, None)
        else:
            envelope = dict(current)
            if slots:
                envelope[SLOTS_KEY] = slots

        wrapper = SecureCookieSession(envelope)
        wrapper.modified = True
        wrapper.permanent = session.permanent
        wrapper.accessed = session.accessed
        super().save_session(app, wrapper, response)


def register_tab_sessions(app):
    app.session_interface = TabSessionInterface()

    @app.url_defaults
    def _preserve_tab_id(endpoint, values):
        tab_id = getattr(g, "tab_id", None)
        if endpoint != "static" and tab_id and "tab" not in values:
            values["tab"] = tab_id
