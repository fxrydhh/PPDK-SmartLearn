"""Flask routes for interactive learning activities and completion handoff."""
from uuid import uuid4

from flask import Blueprint, abort, jsonify, render_template, request, session

from access_settings import dashboard_preferences, get_student_learning_preferences
from dashboards.routes import require_role
from .activity_manager import build_activity_session, get_activity, is_assignable
from .progress_store import get_child_dashboard_data, record_activity_result

learning_bp = Blueprint("learning", __name__)


def _require_child_json():
    if "user_id" not in session:
        return jsonify({"message": "Please log in."}), 401
    if session.get("role") != "Child":
        return jsonify({"message": "Child account required."}), 403
    return None


@learning_bp.route("/activities/<activity_id>")
@require_role("Child")
def play_activity(activity_id):
    activity = get_activity(activity_id)
    if activity is None:
        abort(404)
    prefs = get_student_learning_preferences(session["user_id"])
    preferences = dashboard_preferences()
    rounds = build_activity_session(
        activity_id,
        difficulty=prefs["difficulty"],
        duration=prefs["duration"],
        audio_only=prefs["audio_activity_mode"],
    )
    play_id = uuid4().hex
    session["play_" + activity_id] = play_id
    return render_template(
        "activity_player.html",
        play_id=play_id,
        activity=activity,
        rounds=rounds,
        difficulty=prefs["difficulty"],
        duration=prefs["duration"],
        audio_mode=prefs["audio_activity_mode"],
        preferences=preferences,
        username=session.get("username", ""),
    )


@learning_bp.route("/api/activities/<activity_id>/complete", methods=["POST"])
def complete_activity(activity_id):
    error = _require_child_json()
    if error is not None:
        return error

    if not is_assignable(activity_id):
        return jsonify({"message": "Activity not found."}), 404

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"message": "Invalid JSON payload."}), 400

    if data.get("child_id", session["user_id"]) != session["user_id"]:
        abort(403)
    completion_id = data.get("completion_id", session.get("play_" + activity_id))
    if not isinstance(completion_id, str) or not 1 <= len(completion_id.strip()) <= 100:
        return jsonify({"message": "Missing or invalid completion ID."}), 400

    required_fields = (
        "score",
        "max_score",
        "attempts",
        "correct_count",
        "incorrect_count",
    )
    values = {}
    for field in required_fields:
        value = data.get(field)
        if type(value) is not int:
            return jsonify({"message": f"{field} must be an integer."}), 400
        values[field] = value

    try:
        record = record_activity_result(
            child_id=session["user_id"],
            activity_id=activity_id,
            completion_id=completion_id,
            **values,
        )
    except ValueError as exc:
        return jsonify({"message": str(exc)}), 400

    return jsonify({
        "record": record,
        "summary": get_child_dashboard_data(session["user_id"]),
    }), 201


@learning_bp.route("/api/child/progress", methods=["GET"])
def child_progress():
    error = _require_child_json()
    if error is not None:
        return error

    return jsonify(get_child_dashboard_data(session["user_id"])), 200
