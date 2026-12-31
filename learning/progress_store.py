"""Adapt tracker history to the learning player and rewards dashboard."""
from contextlib import closing

from access_settings import get_student_learning_preferences
from database.db import get_db_connection
from progress_tracker import services
from . import picture_matching
from .activity_manager import catalogue, get_activity, is_assignable, round_count_for_duration


def calculate_stars(score, max_score, attempts):
    return services.calculate_stars(services.calculate_score(score, max_score))


def compute_badges(rows, total_stars=None):
    """Derive earned badges strictly from saved completion rows."""
    badges = []
    if len(rows) >= 1:
        badges.append({
            "id": "first_activity",
            "title": "First Activity",
            "description": "Completed your first learning activity.",
            "icon": "ribbon",
        })
    completed_ids = {row["activity_id"] for row in rows}
    if "picture_matching" in completed_ids:
        badges.append({
            "id": "picture_matcher",
            "title": "Picture Matcher",
            "description": "Completed Picture Matching.",
            "icon": "match",
        })
    if "number_counting" in completed_ids:
        badges.append({
            "id": "number_counter",
            "title": "Number Counter",
            "description": "Completed Number Counting.",
            "icon": "count",
        })
    if total_stars is None:
        best = {}
        for row in rows:
            key = row["activity_id"]
            best[key] = max(best.get(key, 0), row["stars_earned"])
        total_stars = sum(best.values())
    if total_stars >= 5:
        badges.append({
            "id": "star_explorer",
            "title": "Star Explorer",
            "description": "Earned 5 or more stars.",
            "icon": "star",
        })
    return badges


def _is_strict_int(value):
    return type(value) is int


def record_activity_result(
    child_id,
    activity_id,
    score,
    max_score,
    attempts,
    correct_count,
    incorrect_count,
    completion_id=None,
):
    """Validate and save one completed activity result."""
    if not _is_strict_int(child_id) or child_id <= 0:
        raise ValueError("Invalid child_id.")
    if not is_assignable(activity_id):
        raise ValueError("Unknown activity.")
    for name, val in (
        ("score", score),
        ("max_score", max_score),
        ("attempts", attempts),
        ("correct_count", correct_count),
        ("incorrect_count", incorrect_count),
    ):
        if not _is_strict_int(val):
            raise ValueError(f"{name} must be an integer.")
    if max_score <= 0 or not (0 <= score <= max_score):
        raise ValueError("score must be between 0 and max_score.")
    if attempts < 1:
        raise ValueError("attempts must be at least 1.")
    if correct_count < 0 or incorrect_count < 0:
        raise ValueError("counts cannot be negative.")

    if max(attempts, correct_count, incorrect_count) >= 2**63:
        raise ValueError("Result too large.")
    activity = get_activity(activity_id)
    prefs = get_student_learning_preferences(child_id)
    max_rounds = 9 if activity["base"] == "number_counting" else len(picture_matching.ITEMS)
    expected_rounds = round_count_for_duration(
        activity["round_count"], prefs["duration"], max_rounds=max_rounds
    )
    if (max_score != expected_rounds or
            correct_count != max_score or attempts != correct_count + incorrect_count or
            incorrect_count < max_score - score):
        raise ValueError("Inconsistent activity result.")
    saved = services.save_progress(
        child_id, activity_id, score, max_score, attempts,
        completion_id=completion_id, correct_count=correct_count, incorrect_count=incorrect_count,
    )
    with closing(get_db_connection()) as db:
        row = db.execute("SELECT * FROM learning_progress WHERE id=?",
                         (saved["progress_id"],)).fetchone()
    return player_result(row)


def player_result(row):
    return dict(row, score=row["correct_answers"], max_score=row["total_questions"],
                stars_earned=services.calculate_stars(row["score"]))


def _get_assigned_activity_ids(db, child_id, activities):
    table_exists = db.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'activity_assignments'"
    ).fetchone()
    if not table_exists:
        return []
    rows = db.execute(
        """
        SELECT DISTINCT activity_id
        FROM activity_assignments
        WHERE child_id = ?
        ORDER BY assigned_at DESC, id DESC
        """,
        (child_id,),
    ).fetchall()
    return [row["activity_id"] for row in rows if row["activity_id"] in activities]


def get_child_dashboard_data(child_id):
    """Return real completion stats, stars, badges, recent rows, and assignments."""
    activities = catalogue()
    with closing(get_db_connection()) as db:
        assigned_ids = _get_assigned_activity_ids(db, child_id, activities)

    row_dicts = [player_result(row) for row in services.get_child_progress(child_id)
                 if row["status"] == "Completed"]
    activity_stats = {}
    for row in row_dicts:
        aid = row["activity_id"]
        stats = activity_stats.get(aid)
        if stats is None:
            # Rows are newest-first, so the first row seen is the latest attempt.
            activity_stats[aid] = {
                "completions": 1,
                "best_stars": int(row["stars_earned"]),
                "last_score": int(row["score"]),
                "last_max_score": int(row["max_score"]),
            }
        else:
            stats["completions"] += 1
            if int(row["stars_earned"]) > stats["best_stars"]:
                stats["best_stars"] = int(row["stars_earned"])

    recent_results = []
    for row in row_dicts[:5]:
        meta = activities.get(row["activity_id"])
        recent_results.append({
            "id": row["id"],
            "activity_id": row["activity_id"],
            "activity_title": meta["title"] if meta else row["activity_id"],
            "score": row["score"],
            "max_score": row["max_score"],
            "attempts": row["attempts"],
            "stars_earned": row["stars_earned"],
            "status": row["status"],
            "completed_at": row["completed_at"],
        })

    total_stars = services.get_total_stars(child_id)
    return {
        "completed_count": len(row_dicts),
        "total_stars": total_stars,
        "badges": compute_badges(row_dicts, total_stars),
        "activity_stats": activity_stats,
        "recent_results": recent_results,
        "assigned_activity_ids": assigned_ids,
    }
