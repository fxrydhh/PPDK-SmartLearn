from collections import Counter

from dashboards.classroom import create_classroom_table, list_children, list_memberships
from dashboards.routes import classroom, form_token, require_role

from flask import (
    Flask, render_template, request,
    redirect, url_for, flash, session
)

from database.db import create_users_table
from authentication.auth import (
    register_user,
    authenticate_user,
    get_all_users,
    delete_user
)

app = Flask(__name__)
app.secret_key = "ppdk-smartlearn-development-key-change-later"

# Create database table
create_users_table()
create_classroom_table()
app.register_blueprint(classroom)


@app.route("/")
def home():
    if "user_id" in session:
        return redirect(url_for("dashboard"))

    return redirect(url_for("login"))


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        role = request.form.get("role", "")

        success, message = register_user(username, password, role)

        if success:
            flash(message, "success")
            return redirect(url_for("login"))

        flash(message, "error")

    return render_template("register.html")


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

            return redirect(url_for("dashboard"))

        flash("Invalid username or password.", "error")

    return render_template("login.html")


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

    return render_template("child_dashboard.html")


@app.route("/teacher-dashboard")
@require_role("Teacher")
def teacher_dashboard():
    return render_template(
        "teacher_dashboard.html",
        children=list_children(session["user_id"]),
        token=form_token(),
    )


@app.route("/admin-dashboard")
@require_role("Administrator")
def admin_dashboard():
    users = get_all_users()
    return render_template(
        "admin_dashboard.html",
        users=users,
        counts=Counter(user["role"] for user in users),
        memberships=list_memberships(),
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

    flash(message, "success" if success else "error")

    return redirect(url_for("admin_dashboard"))

@app.route("/admin-delete-user/<int:user_id>", methods=["POST"])
def admin_delete_user(user_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    if session.get("role") != "Administrator":
        return "Access denied! Administrator account required.", 403

    success, message = delete_user(user_id)

    flash(message, "success" if success else "error")

    return redirect(url_for("admin_dashboard"))

@app.route("/logout")
def logout():
    session.clear()
    flash("You have logged out successfully.", "success")
    return redirect(url_for("login"))


if __name__ == "__main__":
    app.run(debug=True)
