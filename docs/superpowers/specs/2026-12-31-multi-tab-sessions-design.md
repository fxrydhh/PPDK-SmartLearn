# Multi-Tab Per-User Sessions (`?tab=<id>`) — Short Design

- **Intent & Why:** Let two or more different users (e.g., `Cikgu Aisyah` and `Adam`, or `admin`) stay logged in simultaneously on separate plain tabs of the same browser window without overwriting each other's session.
- **Goals:**
  - Mint a fresh slot ID (`token_hex(4)`) on `/login` via a hidden form input when no `?tab=` is present.
  - Store each tab's session data inside Flask's existing signed HttpOnly cookie under `_t[tab_id]` using a custom `TabSessionInterface`.
  - Auto-propagate `?tab=<id>` via `app.url_defaults` across all `url_for(...)` links, redirects, and form actions, plus forward `?tab=` in the 7 hardcoded JS URLs/fetches (`static/accessibility.js`, `static/access/editor.js`, `static/learning.js`).
  - Logging out in one tab clears only that tab's slot. Requests without `?tab=` keep using the default top-level slot so all existing tests stay untouched.
- **Non-Goals / Anti-Goals:**
  - No database session table or SPA rewrite.
  - No auth secrets in URLs (`?tab=<id>` is only a validated 4–16 char slot selector; the signed HttpOnly cookie is still required).
  - Cap at 6 concurrent tab slots per browser with LRU eviction so cookies stay within browser limits (~4 KB).
- **Approaches:**
  - *Option 1 — Browser containers/profiles (Rejected):* Zero code, but requires leaving plain Chrome tabs.
  - *Option 2 — Signed-cookie per-tab slots via `?tab=<id>` (Picked):* Minimal diff, works in plain Chrome tabs, leaves route handlers and existing tests unchanged.
  - *Option 3 — `sessionStorage` + auth headers (Dropped):* Incompatible with server-rendered `<a href>` / `<form>` navigation.
- **Left to Builder:** Exact `TabSessionInterface` implementation, form/query/header `tab` extraction (skipping `request.form` on JSON requests), LRU eviction at 6 slots, and unit tests in `tests/test_tab_sessions.py`.
