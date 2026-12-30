"""Shared activity catalogue for Child Dashboard, player, and assignments."""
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
    _ACTIVITIES[activity_id] = dict(definition)


def _public_metadata(definition):
    return {field: definition[field] for field in _PUBLIC_FIELDS if field in definition}


def list_activities():
    """Return public metadata dicts for all registered activities."""
    return [_public_metadata(item) for item in _ACTIVITIES.values()]


def get_activity(activity_id):
    """Return public metadata for `activity_id`, or None if unknown."""
    definition = _ACTIVITIES.get(activity_id)
    if definition is None:
        return None
    return _public_metadata(definition)


def is_assignable(activity_id):
    """Predicate compatible with dashboards.assignment_service."""
    return isinstance(activity_id, str) and activity_id in _ACTIVITIES


def build_activity_session(activity_id):
    """Build a fresh list of round dicts for `activity_id`."""
    definition = _ACTIVITIES.get(activity_id)
    if definition is None:
        raise KeyError(f"Unknown activity: {activity_id}")
    count = definition.get("round_count", 5)
    return definition["build_rounds"](count=count)


register_activity(picture_matching.ACTIVITY)
register_activity(number_counting.ACTIVITY)
