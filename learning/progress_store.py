"""Lightweight SQLite storage for completed activities and earned rewards.

shortcut: Person 4's Progress Tracker is not on main yet; this table uses the
same core fields so Person 4 can extend or swap storage behind these helpers.
"""
from contextlib import closing

from database.db import get_db_connection
from .activity_manager import get_activity, is_assignable


_CREATE_TABLE_SQL = """
    CREATE TABLE IF NOT EXISTS activity_results (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        child_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        activity_id TEXT NOT NULL,
        score INTEGER NOT NULL,
        max_score INTEGER NOT NULL,
        attempts INTEGER NOT NULL,
        correct_count INTEGER NOT NULL,
        incorrect_count INTEGER NOT NULL,
        stars_earned INTEGER NOT NULL,
        status TEXT NOT NULL DEFAULT 'Completed',
        completed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
    )
"""


def create_progress_table(conn=None):
    """Create the activity_results table if it does not exist."""
    if conn is not None:
        conn.execute(_CREATE_TABLE_SQL)
        return
    with closing(get_db_connection()) as db, db:
        db.execute(_CREATE_TABLE_SQL)


def calculate_stars(score, max_score, attempts):
    """Award 1 to 3 stars; completing an activity always earns at least 1 star."""
    if max_score <= 0:
        raise ValueError("max_score must be positive.")
    if score == max_score and attempts <= max_score + 1:
        return 3
    if (score == max_score and attempts <= max_score + 3) or (score / max_score) >= 0.7:
        return 2
    return 1


def compute_badges(rows):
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
    total_stars = sum(int(row["stars_earned"]) for row in rows)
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

    stars_earned = calculate_stars(score, max_score, attempts)

    with closing(get_db_connection()) as db, db:
        create_progress_table(db)
        cursor = db.execute(
            """
            INSERT INTO activity_results (
                child_id,
                activity_id,
                score,
                max_score,
                attempts,
                correct_count,
                incorrect_count,
                stars_earned,
                status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Completed')
            """,
            (
                child_id,
                activity_id,
                score,
                max_score,
                attempts,
                correct_count,
                incorrect_count,
                stars_earned,
            ),
        )
        row = db.execute(
            "SELECT * FROM activity_results WHERE id = ?",
            (cursor.lastrowid,),
        ).fetchone()
    return dict(row)


def _get_assigned_activity_ids(db, child_id):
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
    return [row["activity_id"] for row in rows if is_assignable(row["activity_id"])]


def get_child_dashboard_data(child_id):
    """Return real completion stats, stars, badges, recent rows, and assignments."""
    with closing(get_db_connection()) as db:
        create_progress_table(db)
        rows = db.execute(
            """
            SELECT *
            FROM activity_results
            WHERE child_id = ?
            ORDER BY completed_at DESC, id DESC
            """,
            (child_id,),
        ).fetchall()
        assigned_ids = _get_assigned_activity_ids(db, child_id)

    row_dicts = [dict(row) for row in rows]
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
        meta = get_activity(row["activity_id"])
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

    return {
        "completed_count": len(row_dicts),
        "total_stars": sum(int(row["stars_earned"]) for row in row_dicts),
        "badges": compute_badges(row_dicts),
        "activity_stats": activity_stats,
        "recent_results": recent_results,
        "assigned_activity_ids": assigned_ids,
    }
