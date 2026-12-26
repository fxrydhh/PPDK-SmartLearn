from getpass import getpass
from werkzeug.security import generate_password_hash
from database.db import get_db_connection, create_users_table


def create_admin():
    create_users_table()

    print("=== SmartLearn Administrator Setup ===")

    username = input("Enter administrator username: ").strip()
    password = getpass("Enter administrator password: ")

    if not username or not password:
        print("Username and password are required.")
        return

    password_hash = generate_password_hash(password)

    connection = get_db_connection()

    try:
        connection.execute(
            """
            INSERT INTO users (username, password_hash, role)
            VALUES (?, ?, ?)
            """,
            (username, password_hash, "Administrator")
        )

        connection.commit()
        print("Administrator account created successfully!")

    except Exception as error:
        if "UNIQUE constraint failed" in str(error):
            print("This username already exists.")
        else:
            print("Unable to create administrator account.")

    finally:
        connection.close()


if __name__ == "__main__":
    create_admin()