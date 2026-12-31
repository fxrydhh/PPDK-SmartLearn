
import os
import sqlite3
from pathlib import Path

from database import turso


# ==========================================
# DATABASE CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent
_PROJECT_ROOT = BASE_DIR.parent
_DEFAULT_DATABASE_PATH = BASE_DIR / "smartlearn.db"
DATABASE_PATH = _DEFAULT_DATABASE_PATH


def _load_dotenv(env_path: Path | None = None):
    target = env_path if env_path is not None else _PROJECT_ROOT / ".env"
    if not target.is_file():
        return
    for raw_line in target.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key:
            os.environ.setdefault(key, value)


_load_dotenv()


def is_turso_enabled() -> bool:
    return (
        DATABASE_PATH == _DEFAULT_DATABASE_PATH
        and bool(os.environ.get("TURSO_DATABASE_URL", "").strip())
        and bool(os.environ.get("TURSO_AUTH_TOKEN", "").strip())
    )


def get_db_connection():
    if is_turso_enabled():
        return turso.connect(
            os.environ["TURSO_DATABASE_URL"],
            os.environ["TURSO_AUTH_TOKEN"],
        )
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


# ==========================================
# USERS TABLE
# ==========================================

def create_users_table():
    connection = get_db_connection()

    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL
                    CHECK (
                        role IN (
                            'Child',
                            'Teacher',
                            'Administrator'
                        )
                    ),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        connection.commit()

    finally:
        connection.close()


# ==========================================
# ACCESSIBILITY PREFERENCES TABLE
# ==========================================

def create_accessibility_preferences_table():
    connection = get_db_connection()

    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS accessibility_preferences (
                id INTEGER PRIMARY KEY AUTOINCREMENT,

                user_id INTEGER UNIQUE NOT NULL,

                font_style TEXT DEFAULT 'default',
                font_size TEXT DEFAULT 'medium',
                theme TEXT DEFAULT 'default',

                speech_enabled INTEGER DEFAULT 0,
                word_highlighting INTEGER DEFAULT 0,
                simplified_layout INTEGER DEFAULT 0,
                speech_rate REAL DEFAULT 1.0,

                FOREIGN KEY (user_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE
            )
        """)

        connection.commit()

    finally:
        connection.close()


# ==========================================
# CREATE DEFAULT ACCESSIBILITY PREFERENCES
# ==========================================

def create_default_accessibility_preferences(user_id, connection=None):

    own_connection = connection is None

    if own_connection:
        connection = get_db_connection()

    try:
        connection.execute("""
            INSERT OR IGNORE INTO accessibility_preferences (
                user_id,
                font_style,
                font_size,
                theme,
                speech_enabled,
                word_highlighting,
                simplified_layout
            )
            VALUES (?, 'default', 'medium', 'default', 0, 0, 0)
        """, (user_id,))

        if own_connection:
            connection.commit()

    finally:
        if own_connection:
            connection.close()


# ==========================================
# REPAIR MISSING CHILD PREFERENCES
# ==========================================

def ensure_child_accessibility_preferences():

    connection = get_db_connection()

    try:
        connection.execute("""
            INSERT OR IGNORE INTO accessibility_preferences (user_id)
            SELECT id
            FROM users
            WHERE role = 'Child'
        """)

        connection.commit()

    finally:
        connection.close()


# ==========================================
# GET ACCESSIBILITY PREFERENCES
# ==========================================

def get_accessibility_preferences(user_id):

    connection = get_db_connection()

    try:
        preferences = connection.execute("""
            SELECT
                font_style,
                font_size,
                theme,
                speech_enabled,
                word_highlighting,
                simplified_layout,
                speech_rate
            FROM accessibility_preferences
            WHERE user_id = ?
        """, (user_id,)).fetchone()

        return preferences

    finally:
        connection.close()


# ==========================================
# UPDATE ACCESSIBILITY PREFERENCES
# ==========================================

def update_accessibility_preferences(user_id, preferences):

    connection = get_db_connection()

    try:
        cursor = connection.execute("""
            UPDATE accessibility_preferences
            SET
                font_style = ?,
                font_size = ?,
                theme = ?,
                speech_enabled = ?,
                word_highlighting = ?,
                simplified_layout = ?,
                speech_rate = ?
            WHERE user_id = ?
        """, (
            preferences["font_style"],
            preferences["font_size"],
            preferences["theme"],
            preferences["speech_enabled"],
            preferences["word_highlighting"],
            preferences["simplified_layout"],
            preferences["speech_rate"],
            user_id
        ))

        if cursor.rowcount == 0:
            connection.rollback()
            return False

        connection.commit()
        return True

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()

def ensure_speech_rate_column():

    connection = get_db_connection()

    try:
        columns = connection.execute(
            "PRAGMA table_info(accessibility_preferences)"
        ).fetchall()

        existing_columns = [
            column["name"] for column in columns
        ]

        if "speech_rate" not in existing_columns:
            connection.execute("""
                ALTER TABLE accessibility_preferences
                ADD COLUMN speech_rate REAL DEFAULT 1.0
            """)

        connection.commit()

    finally:
        connection.close()


# ==========================================
# AUDIT LOGS
# ==========================================

def create_audit_logs_table(connection=None):
    own_connection = connection is None
    if own_connection:
        connection = get_db_connection()
    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                actor TEXT NOT NULL,
                role TEXT NOT NULL,
                action TEXT NOT NULL,
                details TEXT NOT NULL DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        if own_connection:
            connection.commit()
    finally:
        if own_connection:
            connection.close()


def log_audit_event(actor, role, action, details=""):
    connection = get_db_connection()
    try:
        create_audit_logs_table(connection)
        connection.execute(
            "INSERT INTO audit_logs (actor, role, action, details) VALUES (?, ?, ?, ?)",
            (str(actor)[:80], str(role)[:40], str(action)[:80], str(details)[:300]),
        )
        connection.commit()
    finally:
        connection.close()


def get_recent_audit_logs(limit=50):
    # shortcut: capped at latest 50 rows with no search or pagination; add filters when log volume grows.
    connection = get_db_connection()
    try:
        create_audit_logs_table(connection)
        return connection.execute(
            "SELECT id, actor, role, action, details, datetime(created_at, '+8 hours') AS created_at FROM audit_logs ORDER BY created_at DESC, id DESC LIMIT ?",
            (int(limit),),
        ).fetchall()
    finally:
        connection.close()


# ==========================================
# USER PROFILES
# ==========================================

def create_user_profiles_table(connection=None):
    own_connection = connection is None
    if own_connection:
        connection = get_db_connection()
    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS user_profiles (
                user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                full_name TEXT NOT NULL DEFAULT '',
                age TEXT NOT NULL DEFAULT '',
                specialization TEXT NOT NULL DEFAULT '',
                support_notes TEXT NOT NULL DEFAULT '',
                bio TEXT NOT NULL DEFAULT '',
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        if own_connection:
            connection.commit()
    finally:
        if own_connection:
            connection.close()


def get_user_profile(user_id):
    connection = get_db_connection()
    try:
        create_user_profiles_table(connection)
        row = connection.execute(
            "SELECT full_name, age, specialization, support_notes, bio, updated_at FROM user_profiles WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        if row:
            return dict(row)
        return {
            "full_name": "",
            "age": "",
            "specialization": "",
            "support_notes": "",
            "bio": "",
            "updated_at": None,
        }
    finally:
        connection.close()


def save_user_profile(user_id, data):
    connection = get_db_connection()
    try:
        create_user_profiles_table(connection)
        connection.execute(
            """INSERT INTO user_profiles (user_id, full_name, age, specialization, support_notes, bio, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
               ON CONFLICT(user_id) DO UPDATE SET
                   full_name=excluded.full_name,
                   age=excluded.age,
                   specialization=excluded.specialization,
                   support_notes=excluded.support_notes,
                   bio=excluded.bio,
                   updated_at=CURRENT_TIMESTAMP""",
            (
                user_id,
                str(data.get("full_name", "")).strip()[:80],
                str(data.get("age", "")).strip()[:20],
                str(data.get("specialization", "")).strip()[:120],
                str(data.get("support_notes", "")).strip()[:400],
                str(data.get("bio", "")).strip()[:400],
            ),
        )
        connection.commit()
    finally:
        connection.close()
