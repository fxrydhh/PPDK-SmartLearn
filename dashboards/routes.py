from functools import wraps
from secrets import compare_digest, token_hex

from flask import Blueprint, abort, flash, redirect, request, session, url_for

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
    changed = change_membership(
        account_id("teacher_id"), account_id("child_id"), request.form.get("action")
    )
    if changed:
        flash("Classroom updated.", "success")
    else:
        flash("No change. Check the accounts and existing classroom links.", "error")
    return redirect(url_for("admin_dashboard"))


@classroom.post("/teacher/learning-goal")
@require_role("Teacher")
def edit_goal():
    goal = request.form.get("learning_goal", "").strip()
    if not goal or len(goal) > 300:
        flash("Enter a learning goal of 1 to 300 characters.", "error")
    elif not save_goal(session["user_id"], account_id("child_id"), goal):
        abort(404)
    else:
        flash("Learning goal saved.", "success")
    return redirect(url_for("teacher_dashboard", _anchor="students"))
