"""Full-page accessibility editor. A missing override inherits the school default."""
import json
from contextlib import closing
from secrets import token_hex, compare_digest

from flask import Blueprint, abort, jsonify, render_template, request, session
from database.db import get_db_connection

access = Blueprint("access", __name__)

# Each list starts with its factory value. Switches use integer flags for SQLite.
GROUPS = {
    "Text and reading": {
        "font_size": ("Text size", ["medium", "small", "large", "extra large"]),
        "font_style": ("Typeface", ["default", "Arial", "OpenDyslexic", "Verdana", "Trebuchet MS"]),
        "spacing": ("Letter spacing", ["default", "wide", "extra wide"]),
        "lines": ("Line spacing", ["default", "1.5", "2"]),
        "bold": ("Bold text", [0, 1]),
        "speech_enabled": ("Read page aloud", [0, 1]),
        "word_highlighting": ("Highlight spoken words", [0, 1]),
    },
    "Colour and display": {
        "theme": ("Theme", ["default", "light", "dark", "soft pastel"]),
        "contrast": ("High contrast", [0, 1]),
        "palette": ("Colour palette", ["default", "protanopia", "deuteranopia", "tritanopia",
                                        "protanomaly", "deuteranomaly"]),
        "motion": ("Reduce animation", [0, 1]),
        "simplified_layout": ("Simplify layout", [0, 1]),
        "indicators": ("Answer feedback", ["both", "icons", "text"]),
    },
    "Audio and sound": {
        "instructions": ("Speak instructions", [0, 1]),
        "feedback": ("Speak feedback", [0, 1]),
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
DEFAULT = {k: v[1][0] for k, v in FIELDS.items()}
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


def read_settings(db, child):
    row = db.execute("SELECT config FROM access_defaults WHERE id=1").fetchone()
    base = {**DEFAULT, **json.loads(row[0])} if row else DEFAULT.copy()
    result = base.copy()
    choices = 3
    if child:
        row = db.execute("SELECT config, choices FROM access_profiles WHERE child_id=?", (child,)).fetchone()
        if row:
            result.update(json.loads(row["config"]))
            choices = row["choices"]
        else:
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
    return base, result, choices


@access.route("/accessibility", defaults={"child": None}, methods=["GET", "POST"])
@access.route("/accessibility/child/<int:child>", methods=["GET", "POST"])
def settings(child):
    with closing(get_db_connection()) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS access_profiles (
            child_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
            config TEXT NOT NULL, choices INTEGER NOT NULL DEFAULT 3)""")
        db.execute("CREATE TABLE IF NOT EXISTS access_defaults (id INTEGER PRIMARY KEY, config TEXT NOT NULL)")
        if request.method == "POST":
            db.execute("BEGIN IMMEDIATE")
        target, name = profile(db, child)
        base, values, choices = read_settings(db, target)
        token = session.setdefault("access_token", token_hex(24))
        if request.method == "GET":
            info = dict(values=values, defaults=base if target else DEFAULT, choices=choices)
            if request.args.get("format") == "json":
                return jsonify(info)
            return render_template("accessibility.html", info=info, groups=GROUPS,
                                   name=name, token=token, teacher=child is not None)
        if not compare_digest(request.headers.get("X-Access-Token", "").encode(), token.encode()):
            abort(403)
        data = request.get_json()
        if not isinstance(data, dict) or not isinstance(data.get("values"), dict):
            abort(400)
        proposed = data["values"]
        if proposed.keys() != FIELDS.keys():
            abort(400)
        for key, value in proposed.items():
            if type(value) not in (str, int, float) or value not in FIELDS[key][1]:
                abort(400)
        if "choices" in data:
            if child is None:
                abort(403)
            choices = data["choices"]
            if type(choices) is not int or choices not in (2, 3, 4):
                abort(400)
        if target:
            overrides = {k: v for k, v in proposed.items() if base[k] != v}
            db.execute("INSERT OR REPLACE INTO access_profiles VALUES (?,?,?)",
                       (target, json.dumps(overrides), choices))
        else:
            db.execute("INSERT OR REPLACE INTO access_defaults VALUES (1,?)", (json.dumps(proposed),))
        return jsonify(saved=True)
