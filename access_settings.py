"""Full-page accessibility editor. A missing override inherits the school default."""
import json
import sqlite3
from contextlib import closing
from secrets import token_hex, compare_digest

from flask import current_app, Blueprint, abort, jsonify, redirect, render_template, request, session, url_for
from database.db import get_db_connection, log_audit_event

access = Blueprint("access", __name__)

DIFFICULTY_OPTIONS = ("easy", "standard", "challenging")
DURATION_OPTIONS = ("short", "standard", "extended")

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
        "speech_enabled": ("Show reading controls", [1, 0]),
        "hover_reading": ("Read lines on mouse hover", [1, 0]),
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

TEACHER_GROUPS = {
    "Colour and display": {
        "theme": FIELDS["theme"],
        "contrast": FIELDS["contrast"],
        "colour_filter": FIELDS["colour_filter"],
        "motion": FIELDS["motion"],
        "simplified_layout": FIELDS["simplified_layout"],
    },
    "Text and reading": {
        "font_size": FIELDS["font_size"],
        "font_style": FIELDS["font_style"],
        "spacing": FIELDS["spacing"],
        "lines": FIELDS["lines"],
        "bold": FIELDS["bold"],
        "speech_enabled": FIELDS["speech_enabled"],
        "hover_reading": FIELDS["hover_reading"],
        "word_highlighting": FIELDS["word_highlighting"],
    },
    "Audio and sound": {
        "speech_rate": FIELDS["speech_rate"],
        "volume": FIELDS["volume"],
    },
    "Buttons and spacing": {
        "buttons": FIELDS["buttons"],
        "gap": FIELDS["gap"],
    },
}
TEACHER_FIELDS = {k: v for group in TEACHER_GROUPS.values() for k, v in group.items()}
TEACHER_DEFAULT = {k: v[1][0] for k, v in TEACHER_FIELDS.items()}
TEACHER_DEFAULT["volume"] = 75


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


def _normalize_learning_prefs(choices=3, difficulty="standard", duration="standard"):
    if type(choices) is not int or choices not in (2, 3, 4):
        choices = 3
    if difficulty not in DIFFICULTY_OPTIONS:
        difficulty = "standard"
    if duration not in DURATION_OPTIONS:
        duration = "standard"
    return choices, difficulty, duration


def ensure_profiles(db):
    db.execute("""CREATE TABLE IF NOT EXISTS access_profiles (
        child_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
        config TEXT NOT NULL,
        choices INTEGER NOT NULL DEFAULT 3,
        difficulty TEXT NOT NULL DEFAULT 'standard',
        duration TEXT NOT NULL DEFAULT 'standard')""")
    db.execute("CREATE TABLE IF NOT EXISTS access_defaults (id INTEGER PRIMARY KEY, config TEXT NOT NULL)")
    db.execute("""CREATE TABLE IF NOT EXISTS teacher_access_profiles (
        teacher_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
        config TEXT NOT NULL)""")
    columns = {row["name"] for row in db.execute("PRAGMA table_info(access_profiles)")}
    if "difficulty" not in columns:
        db.execute("ALTER TABLE access_profiles ADD COLUMN difficulty TEXT NOT NULL DEFAULT 'standard'")
    if "duration" not in columns:
        db.execute("ALTER TABLE access_profiles ADD COLUMN duration TEXT NOT NULL DEFAULT 'standard'")


ensure_access_tables = ensure_profiles


def valid_config(row, allowed_fields=PROFILE_FIELDS):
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
            if (key in allowed_fields and type(value) in (str, int, float) and value in allowed_fields[key][1])
            or (allowed_fields is PROFILE_FIELDS and key == "display_mode" and value in MODES)}


def read_settings(db, child):
    defaults = valid_config(db.execute("SELECT config FROM access_defaults WHERE id=1").fetchone())
    school_mode = defaults.pop("display_mode", None)
    base = {**DEFAULT, **defaults}
    result = base.copy()
    choices, difficulty, duration = 3, "standard", "standard"
    mode = None
    if child:
        row = db.execute(
            "SELECT config, choices, difficulty, duration FROM access_profiles WHERE child_id=?",
            (child,),
        ).fetchone()
        if row:
            overrides = valid_config(row)
            mode = overrides.pop("display_mode", None)
            result.update(overrides)
            choices, difficulty, duration = _normalize_learning_prefs(
                row["choices"], row["difficulty"], row["duration"]
            )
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
    return base, result, choices, mode, school_mode, difficulty, duration


def read_teacher_settings(db, teacher_id):
    result = TEACHER_DEFAULT.copy()
    row = db.execute(
        "SELECT config FROM teacher_access_profiles WHERE teacher_id=?",
        (teacher_id,),
    ).fetchone()
    if row:
        result.update(valid_config(row, allowed_fields=TEACHER_FIELDS))
    return TEACHER_DEFAULT.copy(), result


def get_student_learning_preferences(child_id):
    with closing(get_db_connection()) as db, db:
        ensure_profiles(db)
        row = db.execute(
            "SELECT choices, difficulty, duration FROM access_profiles WHERE child_id=?",
            (child_id,),
        ).fetchone()
    if not row:
        return {"choices": 3, "difficulty": "standard", "duration": "standard"}
    choices, difficulty, duration = _normalize_learning_prefs(
        row["choices"], row["difficulty"], row["duration"]
    )
    return {"choices": choices, "difficulty": difficulty, "duration": duration}


def get_students_learning_summary(child_ids):
    summary = {
        cid: {"choices": 3, "difficulty": "standard", "duration": "standard", "custom_count": 0}
        for cid in child_ids
    }
    if not child_ids:
        return summary
    with closing(get_db_connection()) as db, db:
        ensure_profiles(db)
        placeholders = ",".join("?" for _ in child_ids)
        rows = db.execute(
            f"""SELECT child_id, config, choices, difficulty, duration
                FROM access_profiles
                WHERE child_id IN ({placeholders})""",
            tuple(child_ids),
        ).fetchall()
    for row in rows:
        choices, difficulty, duration = _normalize_learning_prefs(
            row["choices"], row["difficulty"], row["duration"]
        )
        try:
            custom_count = len(json.loads(row["config"]))
        except (TypeError, ValueError):
            custom_count = 0
        summary[row["child_id"]] = {
            "choices": choices,
            "difficulty": difficulty,
            "duration": duration,
            "custom_count": custom_count,
        }
    return summary


def dashboard_preferences():
    token = session.setdefault("access_token", token_hex(24))
    try:
        with closing(get_db_connection()) as db, db:
            ensure_profiles(db)
            _, values, choices, mode, school_mode, difficulty, duration = read_settings(db, session["user_id"])
        if not mode:
            mode = "focus" if values["focus"] else "calm" if values["calm"] else school_mode
        return dict(
            values=values,
            choices=choices,
            difficulty=difficulty,
            duration=duration,
            mode=mode or "calm",
            token=token,
        )
    except sqlite3.Error:
        current_app.logger.exception("Could not load dashboard preferences")
        return dict(
            values=DEFAULT,
            choices=3,
            difficulty="standard",
            duration="standard",
            mode="calm",
            token=token,
            unavailable=True,
        )


def teacher_dashboard_preferences():
    token = session.setdefault("access_token", token_hex(24))
    try:
        with closing(get_db_connection()) as db, db:
            ensure_profiles(db)
            _, values = read_teacher_settings(db, session["user_id"])
        return dict(values=values, token=token)
    except sqlite3.Error:
        current_app.logger.exception("Could not load teacher accessibility preferences")
        return dict(values=TEACHER_DEFAULT.copy(), token=token, unavailable=True)


def save_child(db, child, values, base, choices, mode, difficulty=None, duration=None):
    overrides = {key: value for key, value in values.items() if base[key] != value}
    if mode:
        overrides["display_mode"] = mode
    if difficulty is None or duration is None:
        existing = db.execute(
            "SELECT difficulty, duration FROM access_profiles WHERE child_id=?",
            (child,),
        ).fetchone()
        if difficulty is None:
            difficulty = existing["difficulty"] if existing and existing["difficulty"] in DIFFICULTY_OPTIONS else "standard"
        if duration is None:
            duration = existing["duration"] if existing and existing["duration"] in DURATION_OPTIONS else "standard"
    db.execute(
        """INSERT INTO access_profiles (child_id, config, choices, difficulty, duration)
           VALUES (?, ?, ?, ?, ?)
           ON CONFLICT(child_id) DO UPDATE SET
               config=excluded.config,
               choices=excluded.choices,
               difficulty=excluded.difficulty,
               duration=excluded.duration""",
        (child, json.dumps(overrides), choices, difficulty, duration),
    )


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
                base, values, choices, _, _, difficulty, duration = read_settings(db, child)
                save_child(db, child, values, base, choices, data["mode"], difficulty, duration)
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
        base, values, choices, mode, school_mode, difficulty, duration = read_settings(db, target)
        token = session.setdefault("access_token", token_hex(24))
        role = session.get("role")
        if request.method == "GET":
            info = dict(
                values=values,
                defaults=base if target else DEFAULT,
                choices=choices,
                difficulty=difficulty,
                duration=duration,
                token=token,
            )
            if request.args.get("format") == "json":
                return jsonify(info)
            info["mode"] = mode or ("focus" if values["focus"] else "calm" if values["calm"] else school_mode or "calm")
            if child is not None:
                back_url = url_for("teacher_dashboard")
            elif role == "Administrator":
                back_url = url_for("admin_dashboard")
            else:
                back_url = url_for("child_dashboard")
            access_url = url_for("access.teacher_settings") if role == "Teacher" else url_for("access.settings")
            return render_template(
                "accessibility.html",
                info=info,
                groups=GROUPS,
                name=name,
                token=token,
                teacher=child is not None,
                is_teacher_self=False,
                back_url=back_url,
                access_url=access_url,
            )
        if not compare_digest(request.headers.get("X-Access-Token", "").encode(), token.encode()):
            abort(403)
        data = request.get_json(silent=True)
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
        if any(k in data for k in ("choices", "difficulty", "duration")):
            if child is None:
                abort(403)
        if "choices" in data:
            choices = data["choices"]
            if type(choices) is not int or choices not in (2, 3, 4):
                abort(400)
        if "difficulty" in data:
            difficulty = data["difficulty"]
            if not isinstance(difficulty, str) or difficulty not in DIFFICULTY_OPTIONS:
                abort(400)
        if "duration" in data:
            duration = data["duration"]
            if not isinstance(duration, str) or duration not in DURATION_OPTIONS:
                abort(400)
        # Explicit changes to the sensory switches also update the initial dashboard view.
        changed = any(proposed[k] != values[k] for k in ("focus", "calm"))
        if changed:
            mode = "focus" if proposed["focus"] else "calm" if proposed["calm"] else "default"
        if target:
            save_child(db, target, proposed, base, choices, mode, difficulty, duration)
            audit_details = f"Updated profile for {name}"
        else:
            if changed or school_mode:
                proposed["display_mode"] = mode if changed else school_mode
            db.execute("INSERT OR REPLACE INTO access_defaults VALUES (1,?)", (json.dumps(proposed),))
            audit_details = "Updated school defaults"
    log_audit_event(session.get("username", str(session.get("user_id", ""))), session.get("role", "Unknown"), "Update accessibility", audit_details)
    return jsonify(saved=True)


@access.route("/teacher/accessibility", methods=["GET", "POST"])
def teacher_settings():
    actor = session.get("user_id")
    if not actor:
        if request.method == "POST" or request.args.get("format") == "json":
            abort(401)
        return redirect(url_for("login"))
    with closing(get_db_connection()) as db, db:
        ensure_profiles(db)
        if request.method == "POST":
            db.execute("BEGIN IMMEDIATE")
        user = db.execute("SELECT username, role FROM users WHERE id=?", (actor,)).fetchone()
        if not user or user["role"] != "Teacher" or session.get("role") != "Teacher":
            abort(403)
        defaults, values = read_teacher_settings(db, actor)
        token = session.setdefault("access_token", token_hex(24))
        if request.method == "GET":
            info = dict(values=values, defaults=defaults, token=token)
            if request.args.get("format") == "json":
                return jsonify(info)
            return render_template(
                "accessibility.html",
                info=info,
                groups=TEACHER_GROUPS,
                name=f"{user['username']} · Personal Settings",
                token=token,
                teacher=False,
                is_teacher_self=True,
                back_url=url_for("teacher_dashboard"),
                access_url=url_for("access.teacher_settings"),
            )
        if not compare_digest(request.headers.get("X-Access-Token", "").encode(), token.encode()):
            abort(403)
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or not isinstance(data.get("values"), dict):
            abort(400)
        proposed = data["values"]
        proposed.setdefault("colour_filter", values["colour_filter"])
        if proposed.get("theme") == "soft pastel":
            proposed["theme"] = "warm paper"
        if proposed.keys() != TEACHER_FIELDS.keys():
            abort(400)
        for key, value in proposed.items():
            if type(value) not in (str, int, float) or value not in TEACHER_FIELDS[key][1]:
                abort(400)
        overrides = {key: value for key, value in proposed.items() if defaults[key] != value}
        db.execute(
            "INSERT OR REPLACE INTO teacher_access_profiles (teacher_id, config) VALUES (?, ?)",
            (actor, json.dumps(overrides)),
        )
        actor_name = user["username"]
    log_audit_event(actor_name, "Teacher", "Update accessibility", "Updated personal teacher settings")
    return jsonify(saved=True)
