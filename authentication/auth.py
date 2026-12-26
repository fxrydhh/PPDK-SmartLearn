
from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)

from database.db import (
    get_db_connection,
    create_default_accessibility_preferences
)


# ==========================================
# REGISTER USER
# ==========================================

def register_user(username, password, role):

    allowed_roles = ["Child", "Teacher"]

    if role not in allowed_roles:
        return False, "Invalid user role."

    if not username or not password:
        return False, "Username and password are required."

    password_hash = generate_password_hash(password)

    connection = get_db_connection()

    try:
        cursor = connection.execute("""
            INSERT INTO users (
                username,
                password_hash,
                role
            )
            VALUES (?, ?, ?)
        """, (username, password_hash, role))

        user_id = cursor.lastrowid

        if user_id is None:
            raise RuntimeError("Unable to generate user ID.")

        # Create preferences for Child accounts only
        if role == "Child":
            create_default_accessibility_preferences(
                user_id,
                connection
            )

        connection.commit()

        return True, "User registered successfully."

    except Exception as error:

        connection.rollback()

        if "UNIQUE constraint failed" in str(error):
            return False, "Username already exists."

        print("Registration error:", repr(error))

        return False, "Registration failed."

    finally:
        connection.close()


# ==========================================
# AUTHENTICATE USER
# ==========================================

def authenticate_user(username, password):

    connection = get_db_connection()

    try:
        user = connection.execute("""
            SELECT *
            FROM users
            WHERE username = ?
        """, (username,)).fetchone()

        if user and check_password_hash(
            user["password_hash"],
            password
        ):
            return user

        return None

    finally:
        connection.close()


# ==========================================
# GET ALL USERS
# ==========================================

def get_all_users():

    connection = get_db_connection()

    try:
        users = connection.execute("""
            SELECT
                id,
                username,
                role,
                created_at
            FROM users
            ORDER BY id ASC
        """).fetchall()

        return users

    finally:
        connection.close()


# ==========================================
# DELETE USER
# ==========================================

def delete_user(user_id):

    connection = get_db_connection()

    try:
        user = connection.execute("""
            SELECT role
            FROM users
            WHERE id = ?
        """, (user_id,)).fetchone()

        if not user:
            return False, "User not found."

        if user["role"] == "Administrator":
            return False, "Administrator accounts cannot be deleted."

        connection.execute("""
            DELETE FROM users
            WHERE id = ?
        """, (user_id,))

        connection.commit()

        return True, "User deleted successfully."

    except Exception as error:

        connection.rollback()

        print("Delete user error:", repr(error))

        return False, "Unable to delete user."

    finally:
        connection.close()
