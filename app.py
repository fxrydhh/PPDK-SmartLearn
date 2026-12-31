import os
import sqlite3
from collections import Counter
from contextlib import closing
from secrets import compare_digest

from access_settings import (
    access,
    dashboard_preferences,
    ensure_access_tables,
    get_students_learning_summary,
    MODES,
)
from database.db import get_db_connection, is_turso_enabled
from dashboards.assignment_service import create_assignment_table, get_teacher_assignments
from learning.activity_manager import create_content_table, catalogue
from progress_tracker.routes import progress
from progress_tracker.services import create_progress_table, get_progress_summary, overall_progress

from dashboards.classroom import create_classroom_table, list_children, list_memberships
from dashboards.routes import classroom, form_token, require_role
from learning import (
    get_child_dashboard_data,
    learning_bp,
    list_activities,
)

from flask import (
    Flask, render_template, request,
    redirect, url_for, flash, session, jsonify
)

from database.db import (
    create_accessibility_preferences_table,
    create_audit_logs_table,
    create_user_profiles_table,
    create_users_table,
    ensure_child_accessibility_preferences,
    ensure_speech_rate_column,
    get_accessibility_preferences,
    get_recent_audit_logs,
    get_user_profile,
    log_audit_event,
    save_user_profile,
    update_accessibility_preferences
)

from authentication.auth import (
    register_user,
    authenticate_user,
    get_all_users,
    delete_user
)
from authentication.tab_session import current_or_new_tab_id, register_tab_sessions

def configure_app(flask_app):
    on_vercel = bool(os.environ.get("VERCEL"))
    secret = os.environ.get("FLASK_SECRET_KEY", "").strip()
    if on_vercel and not secret:
        raise RuntimeError("FLASK_SECRET_KEY must be set when running on Vercel.")
    if on_vercel and not is_turso_enabled():
        raise RuntimeError("TURSO_DATABASE_URL and TURSO_AUTH_TOKEN must be set when running on Vercel.")
    flask_app.secret_key = secret or "ppdk-smartlearn-development-key-change-later"
    flask_app.config["SESSION_COOKIE_HTTPONLY"] = True
    flask_app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    if on_vercel:
        flask_app.config["SESSION_COOKIE_SECURE"] = True
    return on_vercel


def init_database():
    create_users_table()
    create_accessibility_preferences_table()
    ensure_speech_rate_column()
    create_audit_logs_table()
    create_user_profiles_table()
    create_classroom_table()
    create_progress_table()
    with closing(get_db_connection()) as db, db:
        create_assignment_table(db)
        create_content_table(db)
        ensure_access_tables(db)
    ensure_child_accessibility_preferences()


app = Flask(__name__)
_on_vercel = configure_app(app)
register_tab_sessions(app)
if not _on_vercel:
    init_database()
app.register_blueprint(progress)
app.register_blueprint(classroom)
app.register_blueprint(learning_bp)
app.register_blueprint(access)

@app.route("/")
def home():
    if "user_id" in session:
        return redirect(url_for("dashboard"))

    return redirect(url_for("login"))


@app.route("/register", methods=["GET", "POST"])
def register():
    return redirect(url_for("login"))

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        user = authenticate_user(username, password)

        if user:
            session.clear()
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["role"] = user["role"]
            log_audit_event(user["username"], user["role"], "Login", "Signed in")

            return redirect(url_for("dashboard"))

        if username:
            log_audit_event(username, "Unknown", "Login failed", "Invalid credentials")
        flash("Invalid username or password.", "error")

    return render_template("login.html", tab_id=current_or_new_tab_id())


@app.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        return redirect(url_for("login"))

    role = session.get("role")

    if role == "Child":
        return redirect(url_for("child_dashboard"))

    elif role == "Teacher":
        return redirect(url_for("teacher_dashboard"))

    elif role == "Administrator":
        return redirect(url_for("admin_dashboard"))

    session.clear()
    return redirect(url_for("login"))


@app.route("/child-dashboard")
def child_dashboard():
    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.get("role") != "Child":
        return "Access denied! Child account required.", 403

    try:
        activities = list_activities()
    except sqlite3.Error:
        app.logger.exception("Could not load activities")
        activities = []
    try:
        summary = get_child_dashboard_data(session["user_id"])
        tracker = get_progress_summary(session["user_id"])
    except sqlite3.Error:
        app.logger.exception("Could not load learner progress")
        summary = tracker = None
    assigned_set = set(summary["assigned_activity_ids"]) if summary else set()
    stats = summary["activity_stats"] if summary else {}
    # Keep assigned work easy to find even without a separate Start banner.
    if assigned_set:
        activities.sort(key=lambda activity: activity["id"] not in assigned_set)
    start_activity = (
        next((item for item in activities if item["id"] in assigned_set), None)
        or next((item for item in activities if item["id"] not in stats), None)
        or (activities[0] if activities else None)
    )
    return render_template(
        "child_dashboard.html",
        activities=activities,
        summary=summary,
        tracker=tracker,
        start_activity=start_activity,
        preferences=dashboard_preferences(),
        modes=MODES,
    )


@app.route("/teacher-dashboard")
@require_role("Teacher")
def teacher_dashboard():
    teacher = session["user_id"]
    children = list_children(teacher)
    students = {child["id"]: child["username"] for child in children}
    with closing(get_db_connection()) as db:
        assignments = get_teacher_assignments(db, teacher)
    return render_template(
        "teacher_dashboard.html",
        children=children, students=students, activities=catalogue(),
        assignments=assignments,
        summaries={key: get_progress_summary(key) for key in students},
        student_prefs=get_students_learning_summary(list(students.keys())),
        token=form_token(),
    )


@app.route("/admin-dashboard")
@require_role("Administrator")
def admin_dashboard():
    users = get_all_users()
    return render_template(
        "admin_dashboard.html",
        users=users, activities=list_activities(), overall=overall_progress(),
        counts=Counter(user["role"] for user in users),
        memberships=list_memberships(),
        audit_logs=get_recent_audit_logs(),
        token=form_token(),
    )


@app.route("/admin-add-user", methods=["POST"])
def admin_add_user():
    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.get("role") != "Administrator":
        return "Access denied! Administrator account required.", 403

    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    role = request.form.get("role", "")

    success, message = register_user(username, password, role)
    if success:
        log_audit_event(session.get("username", str(session["user_id"])), "Administrator", "Create user", f"Created {username} ({role})")

    flash(message, "success" if success else "error")

    return redirect(url_for("admin_dashboard"))

@app.route("/admin-delete-user/<int:user_id>", methods=["POST"])
def admin_delete_user(user_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.get("role") != "Administrator":
        return "Access denied! Administrator account required.", 403

    success, message = delete_user(user_id)
    if success:
        log_audit_event(session.get("username", str(session["user_id"])), "Administrator", "Delete user", f"Deleted user ID {user_id}")

    flash(message, "success" if success else "error")

    return redirect(url_for("admin_dashboard"))

@app.route("/profile", methods=["GET", "POST"])
def user_profile():
    if "user_id" not in session:
        return redirect(url_for("login"))
    role = session.get("role")
    if role not in ("Child", "Teacher"):
        return "Access denied! Child or Teacher account required.", 403
    user_id = session["user_id"]
    with closing(get_db_connection()) as db:
        user = db.execute("SELECT id, username, role, created_at FROM users WHERE id = ?", (user_id,)).fetchone()
    if not user:
        return redirect(url_for("logout"))
    current = get_user_profile(user_id)
    token = form_token()
    if request.method == "POST":
        if not compare_digest(request.form.get("token", "").encode(), token.encode()):
            return "Invalid form token.", 403
        data = {
            "full_name": request.form.get("full_name", ""),
            "age": request.form.get("age", "") if role == "Child" else current["age"],
            "specialization": request.form.get("specialization", "") if role == "Teacher" else current["specialization"],
            "support_notes": request.form.get("support_notes", "") if role == "Child" else current["support_notes"],
            "bio": request.form.get("bio", ""),
        }
        save_user_profile(user_id, data)
        log_audit_event(user["username"], role, "Update profile", f"Updated own {role.lower()} profile")
        flash("Profile saved.", "success")
        return redirect(url_for("user_profile"))
    linked_count = len(list_children(user_id)) if role == "Teacher" else None
    return render_template(
        "profile.html",
        account=user,
        profile=current,
        profile_role=role,
        teacher_editing=False,
        preferences=dashboard_preferences() if role == "Child" else None,
        linked_count=linked_count,
        back_url=url_for("teacher_dashboard") if role == "Teacher" else url_for("child_dashboard"),
        access_url=url_for("access.settings") if role == "Child" else None,
        token=token,
    )


@app.route("/profile/child/<int:child_id>", methods=["GET", "POST"])
@require_role("Teacher")
def child_profile_for_teacher(child_id):
    teacher_id = session["user_id"]
    if not any(c["id"] == child_id for c in list_children(teacher_id)):
        return "Access denied! Child is not linked to your classroom.", 403
    with closing(get_db_connection()) as db:
        user = db.execute("SELECT id, username, role, created_at FROM users WHERE id = ? AND role = 'Child'", (child_id,)).fetchone()
    if not user:
        return "Student not found.", 404
    current = get_user_profile(child_id)
    token = form_token()
    if request.method == "POST":
        if not compare_digest(request.form.get("token", "").encode(), token.encode()):
            return "Invalid form token.", 403
        data = {
            "full_name": request.form.get("full_name", ""),
            "age": request.form.get("age", ""),
            "specialization": current["specialization"],
            "support_notes": request.form.get("support_notes", ""),
            "bio": current["bio"],
        }
        save_user_profile(child_id, data)
        log_audit_event(session.get("username", str(teacher_id)), "Teacher", "Update student profile", f"Updated profile for {user['username']}")
        flash("Student profile saved.", "success")
        return redirect(url_for("child_profile_for_teacher", child_id=child_id))
    return render_template(
        "profile.html",
        account=user,
        profile=current,
        profile_role="Child",
        teacher_editing=True,
        preferences=None,
        linked_count=None,
        back_url=url_for("teacher_dashboard", _anchor="students"),
        access_url=None,
        token=token,
    )


@app.route("/logout")
def logout():
    if session.get("username"):
        log_audit_event(session["username"], session.get("role", "Unknown"), "Logout", "Signed out")
    session.clear()
    flash("You have logged out successfully.", "success")
    return redirect(url_for("login"))

@app.route("/api/accessibility-preferences", methods=["GET"])
def api_get_accessibility_preferences():

    if "user_id" not in session:
        return jsonify({
            "message": "Please log in."
        }), 401

    if session.get("role") != "Child":
        return jsonify({
            "message": "Child account required."
        }), 403

    user_id = session["user_id"]

    preferences = get_accessibility_preferences(user_id)

    if preferences is None:
        return jsonify({
            "message": "Accessibility preferences not found."
        }), 404

    return jsonify(dict(preferences)), 200

@app.route("/api/accessibility-preferences", methods=["POST"])
def api_update_accessibility_preferences():

    if "user_id" not in session:
        return jsonify({
            "message": "Please log in."
        }), 401

    if session.get("role") != "Child":
        return jsonify({
            "message": "Child account required."
        }), 403

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "message": "Invalid request data."
        }), 400

    allowed_values = {
        "font_style": [
            "default", "arial", "verdana", "trebuchet"
        ],
        "font_size": [
            "small", "medium", "large"
        ],
        "theme": [
            "default", "light", "dark", "high-contrast"
        ]
    }

    preferences = {}

    for field, allowed in allowed_values.items():

        value = data.get(field)

        if value not in allowed:
            return jsonify({
                "message": f"Invalid {field} value."
            }), 400

        preferences[field] = value

    rate = data.get("speech_rate", 1.0)
    if (type(rate) not in (int, float) or not 0.5 <= rate <= 2.0
            or round(rate, 1) != rate):
        return jsonify({"message": "Invalid speech_rate value."}), 400
    preferences["speech_rate"] = rate

    boolean_fields = [
        "speech_enabled",
        "word_highlighting",
        "simplified_layout"
    ]

    for field in boolean_fields:

        value = data.get(field)

        if value not in (0, 1, False, True):
            return jsonify({
                "message": f"Invalid {field} value."
            }), 400

        preferences[field] = int(value)

    try:
        success = update_accessibility_preferences(
            session["user_id"],
            preferences
        )

        if not success:
            return jsonify({
                "message": "Accessibility preferences not found."
            }), 404

        return jsonify({
            "message": "Accessibility preferences saved successfully."
        }), 200

    except Exception as error:

        app.logger.exception(
            "Accessibility preference update failed"
        )

        return jsonify({
            "message": "Unable to save accessibility preferences."
        }), 500

if __name__ == "__main__":
    app.run(debug=True)

