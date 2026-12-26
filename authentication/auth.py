
from werkzeug.security import generate_password_hash, check_password_hash
from database.db import get_db_connection


def register_user(username, password, role):
    allowed_roles = ["Child", "Teacher"]

    if role not in allowed_roles:
        return False, "Invalid user role."

    if not username or not password:
        return False, "Username and password are required."

    password_hash = generate_password_hash(password)

    connection = get_db_connection()

    try:
        connection.execute(
            """
            INSERT INTO users (username, password_hash, role)
            VALUES (?, ?, ?)
            """,
            (username, password_hash, role)
        )

        connection.commit()
        return True, "User registered successfully."

    except Exception as error:
        if "UNIQUE constraint failed" in str(error):
            return False, "Username already exists."

        return False, "Registration failed."

    finally:
        connection.close()


def authenticate_user(username, password):
    connection = get_db_connection()

    user = connection.execute(
        "SELECT * FROM users WHERE username = ?",
        (username,)
    ).fetchone()

    connection.close()

    if user and check_password_hash(user["password_hash"], password):
        return user

    return None


def get_all_users():
    connection = get_db_connection()

    try:
        users = connection.execute(
            """
            SELECT id, username, role, created_at
            FROM users
            ORDER BY id ASC
            """
        ).fetchall()

        return users

    finally:
        connection.close()

def delete_user(user_id):
    connection = get_db_connection()

    try:
        user = connection.execute(
            "SELECT role FROM users WHERE id = ?",
            (user_id,)
        ).fetchone()

        if not user:
            return False, "User not found."

        if user["role"] == "Administrator":
            return False, "Administrator accounts cannot be deleted."

        connection.execute(
            "DELETE FROM users WHERE id = ?",
            (user_id,)
        )

        connection.commit()
        return True, "User deleted successfully."

    finally:
        connection.close()