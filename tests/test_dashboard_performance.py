
import time
import unittest
import tempfile

from pathlib import Path
from unittest.mock import patch
from contextlib import closing

from database import db

from progress_tracker.services import (
    create_progress_table,
    save_progress
)


class DashboardPerformanceTests(unittest.TestCase):

    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_directory.cleanup)

        test_db = Path(self.temp_directory.name) / "performance.db"

        self.db_patch = patch.object(db, "DATABASE_PATH", test_db)
        self.db_patch.start()
        self.addCleanup(self.db_patch.stop)

        from app import app

        self.client = app.test_client()

        db.create_users_table()
        create_progress_table()

        with closing(db.get_db_connection()) as conn:
            conn.execute(
                """
                INSERT INTO users
                (username, password_hash, role)
                VALUES (?, ?, ?)
                """,
                ("performance_child", "unused", "Child")
            )
            conn.commit()

        for _ in range(100):
            save_progress(1, "picture_matching", 8, 10)

        with self.client.session_transaction() as session:
            session["user_id"] = 1
            session["username"] = "performance_child"
            session["role"] = "Child"

    def measure_response(self, url, test_name):
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)

        response_times = []

        for _ in range(100):
            start = time.perf_counter()

            response = self.client.get(url)

            end = time.perf_counter()

            response_times.append((end - start) * 1000)

            self.assertEqual(response.status_code, 200)

        average_ms = sum(response_times) / len(response_times)

        print(f"\n{test_name}")
        print(f"Average response time: {average_ms:.6f} ms")
        print(f"Fastest response: {min(response_times):.6f} ms")
        print(f"Slowest response: {max(response_times):.6f} ms")

        self.assertLess(average_ms, 100)

    # TEST 5A: Child Dashboard
    def test_child_dashboard_speed(self):
        self.measure_response(
            "/child-dashboard",
            "Child Dashboard Performance"
        )

    # TEST 5B: Progress History API
    def test_history_api_speed(self):
        self.measure_response(
            "/api/progress/history",
            "Progress History API Performance"
        )

    # TEST 5C: Progress Summary API
    def test_summary_api_speed(self):
        self.measure_response(
            "/api/progress/summary",
            "Progress Summary API Performance"
        )


if __name__ == "__main__":
    unittest.main()
