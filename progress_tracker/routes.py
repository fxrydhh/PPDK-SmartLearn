from flask import Blueprint, jsonify, session

from progress_tracker.services import (
    get_child_progress,
    get_progress_summary
)


progress = Blueprint(
    "progress",
    __name__,
    url_prefix="/api/progress"
)


# ==========================================
# GET CHILD LEARNING HISTORY
# ==========================================

@progress.route("/history", methods=["GET"])
def progress_history():

    if "user_id" not in session:
        return jsonify({
            "error": "Login required."
        }), 401

    if session.get("role") != "Child":
        return jsonify({
            "error": "Access denied."
        }), 403

    child_id = session["user_id"]

    return jsonify(get_child_progress(child_id))


# ==========================================
# GET CHILD PROGRESS SUMMARY
# ==========================================

@progress.route("/summary", methods=["GET"])
def progress_summary():

    if "user_id" not in session:
        return jsonify({
            "error": "Login required."
        }), 401

    if session.get("role") != "Child":
        return jsonify({
            "error": "Access denied."
        }), 403

    child_id = session["user_id"]

    return jsonify(get_progress_summary(child_id))