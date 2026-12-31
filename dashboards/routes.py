from contextlib import closing
from functools import wraps
from secrets import compare_digest, token_hex

from flask import Blueprint, render_template, abort, flash, redirect, request, session, url_for

from database.db import get_db_connection, log_audit_event
from progress_tracker.services import get_child_progress, get_progress_summary, calculate_stars
from .assignment_service import create_assignment
from .classroom import list_children
from .classroom import change_membership, save_goal

classroom = Blueprint("classroom", __name__)


def form_token():
    if "classroom_token" not in session:
        session["classroom_token"] = token_hex(32)
    return session["classroom_token"]


def require_role(role):
    def decorate(view):
        @wraps(view)
        def protected(*args, **kwargs):
            if "user_id" not in session:
                return redirect(url_for("login"))
            if session.get("role") != role:
                abort(403)
            return view(*args, **kwargs)
        return protected
    return decorate


@classroom.before_request
def validate_form():
    if "user_id" not in session:
        return redirect(url_for("login"))
    if request.method == "POST" and not compare_digest(
        request.form.get("token", "").encode(), form_token().encode()
    ):
        abort(403)


def account_id(field):
    value = request.form.get(field, type=int)
    if value is None or not 0 < value < 2**63:
        abort(400)
    return value


@classroom.post("/admin/classroom")
@require_role("Administrator")
def membership():
    teacher_id = account_id("teacher_id")
    child_id = account_id("child_id")
    action = request.form.get("action")
    changed = change_membership(teacher_id, child_id, action)
    if changed:
        label = "Classroom link" if action == "link" else "Classroom unlink"
        log_audit_event(session.get("username", str(session["user_id"])), "Administrator", label, f"Teacher ID {teacher_id}, Child ID {child_id}")
        flash("Classroom updated.", "success")
    else:
        flash("No change. Check the accounts and existing classroom links.", "error")
    return redirect(url_for("admin_dashboard"))


@classroom.post("/teacher/learning-goal")
@require_role("Teacher")
def edit_goal():
    goal = request.form.get("learning_goal", "").strip()
    child_id = account_id("child_id")
    if not goal or len(goal) > 300:
        flash("Enter a learning goal of 1 to 300 characters.", "error")
    elif not save_goal(session["user_id"], child_id, goal):
        abort(404)
    else:
        log_audit_event(session.get("username", str(session["user_id"])), "Teacher", "Update learning goal", f"Child ID {child_id}")
        flash("Learning goal saved.", "success")
    return redirect(url_for("teacher_dashboard", _anchor="students"))

@classroom.post("/teacher/assignments")
@require_role("Teacher")
def assign():
    from learning import is_assignable
    child_id = account_id("child_id")
    activity_id = request.form.get("activity_id")
    with closing(get_db_connection()) as db, db:
        try:
            create_assignment(db, session["user_id"], child_id,
                              activity_id, is_assignable=is_assignable)
        except PermissionError:
            abort(403)
        except ValueError:
            abort(400)
    log_audit_event(session.get("username", str(session["user_id"])), "Teacher", "Assign activity", f"Activity {activity_id} to child ID {child_id}")
    flash("Activity assigned.", "success")
    return redirect(url_for("teacher_dashboard", _anchor="activities"))


@classroom.get("/teacher/reports/<int:child_id>")
@require_role("Teacher")
def report(child_id):
    from access_settings import teacher_dashboard_preferences
    from learning.activity_manager import catalogue
    child = next((c for c in list_children(session["user_id"]) if c["id"] == child_id), None)
    if child is None:
        abort(404)
    return render_template("report.html", child=child, activities=catalogue(),
                           history=get_child_progress(child_id), stars=calculate_stars,
                           summary=get_progress_summary(child_id),
                           teacher_prefs=teacher_dashboard_preferences())


@classroom.post("/admin/content")
@require_role("Administrator")
def content():
    from learning.activity_manager import save_content
    title = request.form.get("title", "").strip()
    try:
        save_content(request.form.get("activity_id"), request.form.get("base"),
                     title, request.form.get("description", "").strip(),
                     request.form.get("instruction", "").strip(), request.form.get("count", type=int))
    except ValueError:
        abort(400)
    log_audit_event(session.get("username", str(session["user_id"])), "Administrator", "Save activity", title)
    flash("Activity saved.", "success")
    return redirect(url_for("admin_dashboard", _anchor="content"))
