"""Idempotent demo seed: 1 admin, 3 teachers, and 21 children (7 per teacher)."""

import os
from contextlib import closing

from werkzeug.security import generate_password_hash

from access_settings import ensure_access_tables
from dashboards.assignment_service import create_assignment_table
from dashboards.classroom import create_classroom_table
from database import db
from learning.activity_manager import create_content_table
from progress_tracker.services import create_progress_table

ADMINS = ("admin",)
TEACHERS = ("Cikgu Aisyah", "Cikgu Mei", "Cikgu Priya")
CHILDREN = (
    "Adam", "Aina", "Amir", "Chong", "Dania", "Esha", "Faris",
    "Hana", "Irfan", "Jia", "Kavya", "Lina", "Mika", "Nadia",
    "Omar", "Putri", "Qistina", "Ravi", "Sofia", "Wei", "Zara",
)

SAMPLE_GOALS = (
    "Match everyday pictures accurately.",
    "Count objects from 1 to 9 independently.",
    "Complete one learning activity with audio cues.",
    "Practice recognising animals and fruits.",
    "Finish activities using calm layout settings.",
    "Build confidence with first-try answers.",
    "Review numbers 1 to 5 before moving up.",
)


def seed_demo(password: str | None = None) -> dict:
    db.create_users_table()
    db.create_accessibility_preferences_table()
    db.ensure_speech_rate_column()
    db.create_audit_logs_table()
    db.create_user_profiles_table()
    create_classroom_table()
    create_progress_table()
    with closing(db.get_db_connection()) as conn, conn:
        create_assignment_table(conn)
        create_content_table(conn)
        ensure_access_tables(conn)

    demo_password = password or os.environ.get("DEMO_SEED_PASSWORD", "123456")
    password_hash = generate_password_hash(demo_password)

    accounts = (
        [(name, "Administrator") for name in ADMINS]
        + [(name, "Teacher") for name in TEACHERS]
        + [(name, "Child") for name in CHILDREN]
    )

    created_users = 0
    created_links = 0
    with closing(db.get_db_connection()) as conn, conn:
        for username, role in accounts:
            cursor = conn.execute(
                """
                INSERT INTO users (username, password_hash, role)
                VALUES (?, ?, ?)
                ON CONFLICT(username) DO NOTHING
                """,
                (username, password_hash, role),
            )
            created_users += cursor.rowcount

        usernames = list(TEACHERS) + list(CHILDREN)
        placeholders = ",".join("?" for _ in usernames)
        rows = conn.execute(
            f"SELECT id, username FROM users WHERE username IN ({placeholders})",
            usernames,
        ).fetchall()
        user_ids = {row["username"]: row["id"] for row in rows}

        for t_idx, teacher_name in enumerate(TEACHERS):
            teacher_id = user_ids[teacher_name]
            assigned_children = CHILDREN[t_idx * 7:(t_idx + 1) * 7]
            for c_idx, child_name in enumerate(assigned_children):
                cursor = conn.execute(
                    """
                    INSERT INTO teacher_children (teacher_id, child_id, learning_goal)
                    VALUES (?, ?, ?)
                    ON CONFLICT(teacher_id, child_id) DO NOTHING
                    """,
                    (teacher_id, user_ids[child_name], SAMPLE_GOALS[c_idx]),
                )
                created_links += cursor.rowcount

    db.ensure_child_accessibility_preferences()

    return {
        "target": "turso" if db.is_turso_enabled() else str(db.DATABASE_PATH),
        "teachers": len(TEACHERS),
        "children": len(CHILDREN),
        "links": len(CHILDREN),
        "created_users": created_users,
        "created_links": created_links,
    }


if __name__ == "__main__":
    summary = seed_demo()
    print(
        f"Seeded {summary['target']}: "
        f"{len(ADMINS)} admin, {summary['teachers']} teachers, {summary['children']} children, "
        f"{summary['links']} links (7 per teacher). "
        f"Created {summary['created_users']} users and {summary['created_links']} links."
    )
