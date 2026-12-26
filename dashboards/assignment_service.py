"""Assignment operations for connections from database.db.get_db_connection.

Callers own transactions and must take the acting user ID from the authenticated
session. Pass the catalogue's is_assignable(activity_id) predicate on writes.
No Flask routes, database initialization or catalogue entries run on import.
"""


def create_assignment_table(db):
    """Opt-in prototype schema. Confirm retention rules before app integration."""
    # No SQLite type affinity on activity_id: preserve integer and text keys.
    db.execute("""
        CREATE TABLE IF NOT EXISTS activity_assignments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            teacher_id INTEGER NOT NULL,
            child_id INTEGER NOT NULL,
            activity_id NOT NULL,
            assigned_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (teacher_id, child_id)
                REFERENCES teacher_children(teacher_id, child_id) ON DELETE CASCADE
        )
    """)


def _check_id(value):
    if type(value) is not int or not 0 < value < 2**63:
        raise ValueError("Expected a positive account ID.")


def validate_assignment(db, teacher_id, child_id, activity_id, *, is_assignable):
    """Raise PermissionError for invalid access or ValueError for invalid IDs."""
    _check_id(teacher_id)
    _check_id(child_id)
    linked = db.execute("""
        SELECT 1 FROM teacher_children m
        JOIN users t ON t.id = m.teacher_id AND t.role = 'Teacher'
        JOIN users c ON c.id = m.child_id AND c.role = 'Child'
        WHERE m.teacher_id = ? AND m.child_id = ?
    """, (teacher_id, child_id)).fetchone()
    if not linked:
        raise PermissionError("Child is outside this teacher's classroom.")

    if type(activity_id) is int:
        valid = 0 < activity_id < 2**63
    else:
        valid = isinstance(activity_id, str) and bool(activity_id.strip())
    if not valid or not is_assignable(activity_id):
        raise ValueError("Unknown or unavailable activity.")


def create_assignment(db, teacher_id, child_id, activity_id, *, is_assignable):
    """Record one assignment and return its ID. The caller commits the write."""
    validate_assignment(db, teacher_id, child_id, activity_id,
                        is_assignable=is_assignable)
    result = db.execute("""
        INSERT INTO activity_assignments (teacher_id, child_id, activity_id)
        VALUES (?, ?, ?)
    """, (teacher_id, child_id, activity_id))
    return result.lastrowid


def _list_assignments(db, user_id, role):
    _check_id(user_id)
    if not db.execute("SELECT 1 FROM users WHERE id = ? AND role = ?",
                      (user_id, role)).fetchone():
        raise PermissionError("Account does not have the required role.")
    column = "teacher_id" if role == "Teacher" else "child_id"
    return db.execute(f"""
        SELECT id, teacher_id, child_id, activity_id, assigned_at
        FROM activity_assignments
        WHERE {column} = ?
        ORDER BY assigned_at DESC, id DESC
    """, (user_id,)).fetchall()


def get_teacher_assignments(db, teacher_id):
    """Return assignments made by this teacher, newest first."""
    return _list_assignments(db, teacher_id, "Teacher")


def get_child_assignments(db, child_id):
    """Return assignments for this child across linked teachers, newest first."""
    return _list_assignments(db, child_id, "Child")
