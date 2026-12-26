"""Classroom membership and teacher-specific learning goals."""
from contextlib import closing

from database.db import get_db_connection


def create_classroom_table():
    with closing(get_db_connection()) as db, db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS teacher_children (
                teacher_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                child_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                learning_goal TEXT NOT NULL DEFAULT '' CHECK(length(learning_goal) <= 300),
                PRIMARY KEY (teacher_id, child_id)
            )
        """)


def list_children(teacher_id):
    with closing(get_db_connection()) as db:
        return db.execute("""
            SELECT c.id, c.username, m.learning_goal
            FROM teacher_children m
            JOIN users c ON c.id = m.child_id AND c.role = 'Child'
            JOIN users t ON t.id = m.teacher_id AND t.role = 'Teacher'
            WHERE m.teacher_id = ?
            ORDER BY c.username COLLATE NOCASE
        """, (teacher_id,)).fetchall()


def list_memberships():
    with closing(get_db_connection()) as db:
        return db.execute("""
            SELECT m.teacher_id, m.child_id, t.username AS teacher, c.username AS child
            FROM teacher_children m
            JOIN users t ON t.id = m.teacher_id
            JOIN users c ON c.id = m.child_id
            ORDER BY t.username, c.username
        """).fetchall()


def change_membership(teacher_id, child_id, action):
    with closing(get_db_connection()) as db, db:
        if action == "link":
            result = db.execute("""
                INSERT INTO teacher_children (teacher_id, child_id)
                SELECT t.id, c.id FROM users t CROSS JOIN users c
                WHERE t.id = ? AND t.role = 'Teacher'
                  AND c.id = ? AND c.role = 'Child'
                ON CONFLICT(teacher_id, child_id) DO NOTHING
            """, (teacher_id, child_id))
        elif action == "unlink":
            result = db.execute("""
                DELETE FROM teacher_children WHERE teacher_id = ? AND child_id = ?
            """, (teacher_id, child_id))
        else:
            return False
        return result.rowcount == 1


def save_goal(teacher_id, child_id, goal):
    with closing(get_db_connection()) as db, db:
        result = db.execute("""
            UPDATE teacher_children SET learning_goal = ?
            WHERE teacher_id = ? AND child_id = ?
        """, (goal, teacher_id, child_id))
        return result.rowcount == 1
