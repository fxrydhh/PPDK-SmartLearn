"""Learning activities, catalogue registry, and lightweight progress handoff."""
from .activity_manager import get_activity, is_assignable, list_activities
from progress_tracker.services import create_progress_table
from .progress_store import get_child_dashboard_data
from .routes import learning_bp

__all__ = [
    "learning_bp",
    "create_progress_table",
    "list_activities",
    "get_activity",
    "is_assignable",
    "get_child_dashboard_data",
]
