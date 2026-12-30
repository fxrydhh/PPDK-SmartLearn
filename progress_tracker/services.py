
from database.db import get_db_connection


# ==========================================
# CREATE LEARNING PROGRESS TABLE
# ==========================================

def create_progress_table():
    connection = get_db_connection()

    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS learning_progress (
                id INTEGER PRIMARY KEY AUTOINCREMENT,

                child_id INTEGER NOT NULL,
                activity_id NOT NULL,

                correct_answers INTEGER NOT NULL
                    CHECK (correct_answers >= 0),

                total_questions INTEGER NOT NULL
                    CHECK (total_questions > 0),

                score REAL NOT NULL
                    CHECK (score >= 0 AND score <= 100),

                attempts INTEGER NOT NULL DEFAULT 1
                    CHECK (attempts > 0),

                status TEXT NOT NULL DEFAULT 'Completed',

                completed_at TIMESTAMP NOT NULL
                    DEFAULT CURRENT_TIMESTAMP,

                CHECK (correct_answers <= total_questions),

                FOREIGN KEY (child_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_progress_child
            ON learning_progress (
                child_id,
                completed_at DESC,
                id DESC
            )
        """)

        connection.commit()

    finally:
        connection.close()

# ==========================================
# CALCULATE ACTIVITY SCORE
# ==========================================

def calculate_score(correct_answers, total_questions):

    if type(correct_answers) is not int:
        raise ValueError("Correct answers must be an integer.")

    if type(total_questions) is not int:
        raise ValueError("Total questions must be an integer.")

    if total_questions <= 0:
        raise ValueError("Total questions must be greater than zero.")

    if correct_answers < 0:
        raise ValueError("Correct answers cannot be negative.")

    if correct_answers > total_questions:
        raise ValueError(
            "Correct answers cannot exceed total questions."
        )

    score = (correct_answers / total_questions) * 100

    return round(score, 2)

# ==========================================
# CALCULATE STARS
# ==========================================

def calculate_stars(score):

    if score >= 80:
        return 3

    elif score >= 50:
        return 2

    else:
        return 1


# ==========================================
# SAVE LEARNING PROGRESS
# ==========================================

def save_progress(
    child_id,
    activity_id,
    correct_answers,
    total_questions,
    attempts=1
):
    score = calculate_score(
        correct_answers,
        total_questions
    )

    if type(attempts) is not int or attempts <= 0:
        raise ValueError("Invalid number of attempts.")

    if type(child_id) is not int or not 0 < child_id < 2**63:
        raise ValueError("Invalid child ID.")

    valid_activity = (
        (type(activity_id) is int and 0 < activity_id < 2**63)
        or
        (isinstance(activity_id, str) and bool(activity_id.strip()))
    )

    if not valid_activity:
        raise ValueError("Invalid activity ID.")

    connection = get_db_connection()

    try:
        child = connection.execute("""
            SELECT id FROM users
            WHERE id = ? AND role = 'Child'
        """, (child_id,)).fetchone()

        if child is None:
            raise ValueError("Child account not found.")

        cursor = connection.execute("""
            INSERT INTO learning_progress (
                child_id,
                activity_id,
                correct_answers,
                total_questions,
                score,
                attempts,
                status
            )
            VALUES (?, ?, ?, ?, ?, ?, 'Completed')
        """, (
            child_id,
            activity_id,
            correct_answers,
            total_questions,
            score,
            attempts
        ))

        connection.commit()

        return {
            "progress_id": cursor.lastrowid,
            "score": score,
            "status": "Completed"
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()

# ==========================================
# GET CHILD LEARNING HISTORY
# ==========================================

def get_child_progress(child_id):

    connection = get_db_connection()

    try:
        records = connection.execute("""
            SELECT
                id,
                child_id,
                activity_id,
                correct_answers,
                total_questions,
                score,
                attempts,
                status,
                completed_at
            FROM learning_progress
            WHERE child_id = ?
            ORDER BY completed_at DESC, id DESC
        """, (child_id,)).fetchall()

        return [dict(record) for record in records]

    finally:
        connection.close()


# ==========================================
# GET PROGRESS SUMMARY
# ==========================================

def get_progress_summary(child_id):

    connection = get_db_connection()

    try:
        summary = connection.execute("""
            SELECT
                COUNT(DISTINCT activity_id)
                    AS completed_activities,
                COUNT(*) AS total_submissions,
                COALESCE(AVG(score), 0)
                    AS average_score,
                COALESCE(MAX(score), 0)
                    AS best_score,
                COALESCE(SUM(attempts), 0)
                    AS total_attempts
            FROM learning_progress
            WHERE child_id = ?
            AND status = 'Completed'
        """, (child_id,)).fetchone()

        return {
            "completed_activities":
                summary["completed_activities"],

            "total_submissions":
                summary["total_submissions"],

            "average_score":
                round(summary["average_score"], 2),

            "best_score":
                round(summary["best_score"], 2),

            "total_attempts":
                summary["total_attempts"],

            "total_stars":
                get_total_stars(child_id)
        }

    finally:
        connection.close()


# ==========================================
# GET TOTAL STARS
# ==========================================

def get_total_stars(child_id):

    connection = get_db_connection()

    try:
        records = connection.execute("""
            SELECT
                activity_id,
                MAX(score) AS best_score
            FROM learning_progress
            WHERE child_id = ?
            AND status = 'Completed'
            GROUP BY activity_id
        """, (child_id,)).fetchall()

        total_stars = sum(
            calculate_stars(record["best_score"])
            for record in records
        )

        return total_stars

    finally:
        connection.close()


