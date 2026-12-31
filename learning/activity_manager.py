"""Shared activity catalogue for Child Dashboard, player, and assignments."""
from contextlib import closing
from uuid import uuid4

from database.db import get_db_connection
from . import number_counting, picture_matching

_PUBLIC_FIELDS = (
    "id",
    "title",
    "category",
    "description",
    "instruction",
    "accent",
    "icon",
    "round_count",
)

_ACTIVITIES = {}


def register_activity(definition):
    """Register or replace an activity definition by its string id."""
    activity_id = definition.get("id")
    if not isinstance(activity_id, str) or not activity_id.strip():
        raise ValueError("Activity id must be a non-empty string.")
    if not callable(definition.get("build_rounds")):
        raise ValueError("Activity definition must provide a callable build_rounds.")
    _ACTIVITIES[activity_id] = {"round_count": 5, **definition}


def _public_metadata(definition):
    return {field: definition[field] for field in _PUBLIC_FIELDS if field in definition}


def create_content_table(db):
    db.execute("""CREATE TABLE IF NOT EXISTS activity_content (
        id TEXT PRIMARY KEY, base TEXT NOT NULL, title TEXT NOT NULL,
        description TEXT NOT NULL, instruction TEXT NOT NULL, round_count INTEGER NOT NULL
    )""")


def catalogue():
    items = {key: dict(_public_metadata(value), base=key)
             for key, value in _ACTIVITIES.items()}
    with closing(get_db_connection()) as db:
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='activity_content'").fetchone():
            for row in db.execute("SELECT * FROM activity_content"):
                if row["base"] in _ACTIVITIES:
                    items[row["id"]] = {**_public_metadata(_ACTIVITIES[row["base"]]), **dict(row)}
    return items


def save_content(activity_id, base, title, description, instruction, count):
    existing = get_activity(activity_id)
    if activity_id:
        if not existing:
            raise ValueError("Unknown activity")
        base = existing["base"]
        count = existing["round_count"]
    else:
        activity_id = uuid4().hex
    if base not in _ACTIVITIES or not count or not 1 <= count <= 9:
        raise ValueError("Invalid activity settings")
    for field, limit in ((title, 80), (description, 300), (instruction, 300)):
        if not field or len(field) > limit:
            raise ValueError("Invalid content")
    with closing(get_db_connection()) as db, db:
        db.execute("""INSERT INTO activity_content
            (id, base, title, description, instruction, round_count) VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET title=excluded.title,
                description=excluded.description, instruction=excluded.instruction""",
            (activity_id, base, title, description, instruction, count))


def list_activities():
    return list(catalogue().values())


def get_activity(activity_id):
    return catalogue().get(activity_id)


def is_assignable(activity_id):
    return isinstance(activity_id, str) and activity_id in catalogue()


def round_count_for_duration(base_count, duration, max_rounds=9):
    if duration == "short":
        return max(1, min(3, base_count))
    if duration == "extended":
        return min(max_rounds, max(base_count, 7))
    return base_count


def build_activity_session(activity_id, difficulty="standard", duration="standard", audio_only=False):
    activity = catalogue()[activity_id]
    base_id = activity["base"]
    if base_id == "number_counting":
        max_rounds = 9
    elif audio_only and base_id == "picture_matching":
        max_rounds = len(picture_matching.SOUND_ITEM_IDS)
    else:
        max_rounds = len(picture_matching.ITEMS)
    count = round_count_for_duration(activity.get("round_count", 5), duration, max_rounds=max_rounds)
    builder = _ACTIVITIES[base_id]["build_rounds"]
    try:
        return builder(count=count, difficulty=difficulty, audio_only=audio_only)
    except TypeError:
        try:
            return builder(count=count, difficulty=difficulty)
        except TypeError:
            return builder(count=count)


register_activity(picture_matching.ACTIVITY)
register_activity(number_counting.ACTIVITY)
