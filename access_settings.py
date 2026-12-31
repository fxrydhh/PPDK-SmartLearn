"""Full-page accessibility editor. A missing override inherits the school default."""
import json
import sqlite3
from contextlib import closing
from secrets import token_hex, compare_digest

from flask import current_app, Blueprint, abort, jsonify, render_template, request, session
from database.db import get_db_connection

access = Blueprint("access", __name__)

# Each list starts with its factory value. Switches use integer flags for SQLite.
GROUPS = {
    "Colour and display": {
        "theme": ("Theme", ["default", "light", "dark", "warm paper"]),
        "contrast": ("High contrast", [0, 1]),
        "colour_filter": ("Colour vision filter", ["none", "deuteranomaly", "deuteranopia",
                                                   "protanomaly", "protanopia", "tritanopia"]),
        "motion": ("Reduce animation", [0, 1]),
        "simplified_layout": ("Simplify layout", [0, 1]),
        "indicators": ("Answer feedback", ["both", "icons", "text"]),
    },
    "Text and reading": {
        "font_size": ("Text size", ["medium", "small", "large", "extra large"]),
        "font_style": ("Typeface", ["default", "Arial", "OpenDyslexic", "Verdana", "Trebuchet MS"]),
        "spacing": ("Letter spacing", ["default", "wide", "extra wide"]),
        "lines": ("Line spacing", ["default", "1.5", "2"]),
        "bold": ("Bold text", [0, 1]),
        "speech_enabled": ("Show reading controls", [0, 1]),
        "hover_reading": ("Read lines on mouse hover", [0, 1]),
        "word_highlighting": ("Highlight spoken words", [0, 1]),
    },
    "Audio and sound": {
        "instructions": ("Show Read instructions button", [0, 1]),
        "feedback": ("Show Read feedback button", [0, 1]),
        "speech_rate": ("Speech speed", [1, .5, .75, 1.25] +
                        [i / 10 for i in range(6, 21) if i != 10]),
        "volume": ("Audio volume", list(range(101))),
        "effects": ("Sound effects", [0, 1]),
        "music": ("Background music", [0, 1]),
    },
    "Interaction and movement": {
        "buttons": ("Button size", ["default", "large", "extra large"]),
        "gap": ("Button spacing", ["default", "wide"]),
        "method": ("Answer method", ["tap", "drag and drop"]),
        "guard": ("Ignore repeated taps", [1, 0]),
        "timer": ("Practice timer", ["off", "default", "extended"]),
    },
    "Focus and comfort": {
        "focus": ("Focus mode", [0, 1]),
        "calm": ("Reduce sensory input", [0, 1]),
        "steps": ("One instruction at a time", [0, 1]),
        "advance": ("Move on automatically", [0, 1]),
        "encourage": ("Encouraging messages", [1, 0]),
        "breaks": ("Break reminder", ["off", "5 min", "10 min", "15 min"]),
    }
}
FIELDS = {k: v for group in GROUPS.values() for k, v in group.items()}
# Keep the former answer palette in stored profiles and legacy JSON responses only.
PROFILE_FIELDS = {**FIELDS, "palette": ("Answer colours", ["default", *FIELDS["colour_filter"][1][1:]])}
DEFAULT = {k: v[1][0] for k, v in PROFILE_FIELDS.items()}
DEFAULT["volume"] = 75


def profile(db, child):
    actor = session.get("user_id")
    user = db.execute("SELECT role FROM users WHERE id=?", (actor,)).fetchone()
    if not user or user["role"] != session.get("role"):
        abort(403)
    role = user["role"]
    if role == "Administrator" and child is None:
        return None, "School defaults"
    if role == "Child" and child is None:
        child = actor
    elif role == "Teacher" and child and child < 2**63:
        if not db.execute("SELECT 1 FROM teacher_children WHERE teacher_id=? AND child_id=?",
                          (actor, child)).fetchone():
            abort(403)
    else:
        abort(403)
    row = db.execute("SELECT username FROM users WHERE id=? AND role='Child'", (child,)).fetchone()
    if not row:
        abort(404)
    return child, row["username"]


MODES = ("default", "calm", "focus")


def ensure_profiles(db):
    db.execute("""CREATE TABLE IF NOT EXISTS access_profiles (
        child_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
        config TEXT NOT NULL, choices INTEGER NOT NULL DEFAULT 3)""")
    db.execute("CREATE TABLE IF NOT EXISTS access_defaults (id INTEGER PRIMARY KEY, config TEXT NOT NULL)")


def valid_config(row):
    if not row:
        return {}
    try:
        values = json.loads(row["config"])
    except (ValueError, TypeError):
        return {}
    if not isinstance(values, dict):
        return {}
    if values.get("theme") == "soft pastel":
        values["theme"] = "warm paper"
    return {key: value for key, value in values.items()
            if (key in PROFILE_FIELDS and type(value) in (str, int, float) and value in PROFILE_FIELDS[key][1])
            or (key == "display_mode" and value in MODES)}


def read_settings(db, child):
    defaults = valid_config(db.execute("SELECT config FROM access_defaults WHERE id=1").fetchone())
    school_mode = defaults.pop("display_mode", None)
    base = {**DEFAULT, **defaults}
    result = base.copy()
    choices = 3
    mode = None
    if child:
        row = db.execute("SELECT config, choices FROM access_profiles WHERE child_id=?", (child,)).fetchone()
        if row:
            overrides = valid_config(row)
            mode = overrides.pop("display_mode", None)
            result.update(overrides)
            choices = row["choices"] if row["choices"] in (2, 3, 4) else 3
        elif db.execute("SELECT 1 FROM sqlite_master WHERE name='accessibility_preferences'").fetchone():
            legacy = db.execute("SELECT * FROM accessibility_preferences WHERE user_id=?", (child,)).fetchone()
            if legacy:
                for k in ("speech_rate", "font_size", "font_style", "theme", "speech_enabled",
                          "word_highlighting", "simplified_layout"):
                    value = legacy[k]
                    if k == "font_style":
                        value = dict(arial="Arial", verdana="Verdana", trebuchet="Trebuchet MS").get(value, value)
                    if value == "high-contrast":
                        result["contrast"] = 1
                    elif value != DEFAULT[k] and value in FIELDS[k][1]:
                        result[k] = value
    return base, result, choices, mode, school_mode


def dashboard_preferences():
    token = session.setdefault("access_token", token_hex(24))
    try:
        with closing(get_db_connection()) as db, db:
            ensure_profiles(db)
            _, values, choices, mode, school_mode = read_settings(db, session["user_id"])
        if not mode:
            mode = "focus" if values["focus"] else "calm" if values["calm"] else school_mode
        return dict(values=values, choices=choices, mode=mode or "calm", token=token)
    except sqlite3.Error:
        current_app.logger.exception("Could not load dashboard preferences")
        return dict(values=DEFAULT, choices=3, mode="calm", token=token, unavailable=True)


def save_child(db, child, values, base, choices, mode):
    overrides = {key: value for key, value in values.items() if base[key] != value}
    if mode:
        overrides["display_mode"] = mode
    db.execute("""INSERT INTO access_profiles (child_id, config, choices) VALUES (?, ?, ?)
                  ON CONFLICT(child_id) DO UPDATE SET config=excluded.config, choices=excluded.choices""",
               (child, json.dumps(overrides), choices))


@access.post("/accessibility/display-mode")
def display_mode():
    token = session.get("access_token")
    if (session.get("role") != "Child" or not token or
            not compare_digest(request.headers.get("X-Access-Token", "").encode(), token.encode())):
        abort(403)
    data = request.get_json()
    if not isinstance(data, dict) or set(data) != {"mode"} or data["mode"] not in MODES:
        abort(400)
    try:
        with closing(get_db_connection()) as db, db:
            ensure_profiles(db)
            db.execute("BEGIN IMMEDIATE")
            child, _ = profile(db, None)
            # Only patch the mode. Keep concurrent edits and inherited defaults intact.
            row = db.execute("SELECT config FROM access_profiles WHERE child_id=?", (child,)).fetchone()
            if row:
                overrides = json.loads(row["config"])
                if not isinstance(overrides, dict):
                    raise ValueError("Invalid child profile")
                overrides["display_mode"] = data["mode"]
                db.execute("UPDATE access_profiles SET config=? WHERE child_id=?",
                           (json.dumps(overrides), child))
            else:
                base, values, choices, _, _ = read_settings(db, child)
                save_child(db, child, values, base, choices, data["mode"])
        return jsonify(saved=True)
    except (sqlite3.Error, ValueError, TypeError):
        current_app.logger.exception("Could not save display mode")
        return jsonify(saved=False), 503


@access.route("/accessibility", defaults={"child": None}, methods=["GET", "POST"])
@access.route("/accessibility/child/<int:child>", methods=["GET", "POST"])
def settings(child):
    with closing(get_db_connection()) as db, db:
        ensure_profiles(db)
        if request.method == "POST":
            db.execute("BEGIN IMMEDIATE")
        target, name = profile(db, child)
        base, values, choices, mode, school_mode = read_settings(db, target)
        token = session.setdefault("access_token", token_hex(24))
        if request.method == "GET":
            info = dict(values=values, defaults=base if target else DEFAULT, choices=choices)
            if request.args.get("format") == "json":
                return jsonify(info)
            info["mode"] = mode or ("focus" if values["focus"] else "calm" if values["calm"] else school_mode or "calm")
            return render_template("accessibility.html", info=info, groups=GROUPS,
                                   name=name, token=token, teacher=child is not None)
        if not compare_digest(request.headers.get("X-Access-Token", "").encode(), token.encode()):
            abort(403)
        data = request.get_json()
        if not isinstance(data, dict) or not isinstance(data.get("values"), dict):
            abort(400)
        proposed = data["values"]
        # An editor opened before the filter was added must preserve the current choice.
        proposed.setdefault("colour_filter", values["colour_filter"])
        proposed.setdefault("hover_reading", values["hover_reading"])
        proposed.setdefault("palette", values["palette"])
        if proposed.get("theme") == "soft pastel":
            proposed["theme"] = "warm paper"
        if proposed.keys() != PROFILE_FIELDS.keys():
            abort(400)
        for key, value in proposed.items():
            if type(value) not in (str, int, float) or value not in PROFILE_FIELDS[key][1]:
                abort(400)
        if "choices" in data:
            if child is None:
                abort(403)
            choices = data["choices"]
            if type(choices) is not int or choices not in (2, 3, 4):
                abort(400)
        # Explicit changes to the sensory switches also update the initial dashboard view.
        changed = any(proposed[k] != values[k] for k in ("focus", "calm"))
        if changed:
            mode = "focus" if proposed["focus"] else "calm" if proposed["calm"] else "default"
        if target:
            save_child(db, target, proposed, base, choices, mode)
        else:
            if changed or school_mode:
                proposed["display_mode"] = mode if changed else school_mode
            db.execute("INSERT OR REPLACE INTO access_defaults VALUES (1,?)", (json.dumps(proposed),))
        return jsonify(saved=True)
