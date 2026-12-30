
import time
import unittest
import tempfile

from pathlib import Path
from unittest.mock import patch
from contextlib import closing

from database import db

from progress_tracker.services import (
    calculate_score,
    create_progress_table,
    save_progress,
    get_child_progress,
    get_progress_summary
)


class PerformanceTests(unittest.TestCase):

    # TEST 1: Score Calculation Speed
    def test_score_calculation_speed(self):
        start = time.perf_counter()

        for _ in range(1000):
            calculate_score(8, 10)

        end = time.perf_counter()
        average_ms = (end - start) * 1000 / 1000

        print(f"\nAverage calculation time: {average_ms:.6f} ms")

        self.assertLess(average_ms, 100)

    # TEST 2: Database Saving Speed
    def test_database_saving_speed(self):
        with tempfile.TemporaryDirectory() as directory:
            test_db = Path(directory) / "performance.db"

            with patch.object(db, "DATABASE_PATH", test_db):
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

                start = time.perf_counter()

                for _ in range(100):
                    save_progress(1, "picture_matching", 8, 10)

                end = time.perf_counter()
                average_ms = (end - start) * 1000 / 100

                print(f"\nAverage database saving time: {average_ms:.6f} ms")

                self.assertLess(average_ms, 100)

    # TEST 3: Progress History Retrieval Speed
    def test_progress_history_retrieval_speed(self):
        with tempfile.TemporaryDirectory() as directory:
            test_db = Path(directory) / "performance.db"

            with patch.object(db, "DATABASE_PATH", test_db):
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

                start = time.perf_counter()

                for _ in range(100):
                    records = get_child_progress(1)

                end = time.perf_counter()
                average_ms = (end - start) * 1000 / 100

                print(f"\nAverage history retrieval time: {average_ms:.6f} ms")

                self.assertEqual(len(records), 100)
                self.assertLess(average_ms, 100)

    # TEST 4: Progress Summary Retrieval Speed
    def test_progress_summary_retrieval_speed(self):
        with tempfile.TemporaryDirectory() as directory:
            test_db = Path(directory) / "performance.db"

            with patch.object(db, "DATABASE_PATH", test_db):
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

                start = time.perf_counter()

                for _ in range(100):
                    summary = get_progress_summary(1)

                end = time.perf_counter()
                average_ms = (end - start) * 1000 / 100

                print(f"\nAverage summary retrieval time: {average_ms:.6f} ms")

                self.assertEqual(summary["completed_activities"], 1)
                self.assertEqual(summary["total_submissions"], 100)
                self.assertEqual(summary["average_score"], 80.0)
                self.assertEqual(summary["best_score"], 80.0)
                self.assertEqual(summary["total_attempts"], 100)
                self.assertEqual(summary["total_stars"], 3)

                self.assertLess(average_ms, 100)


if __name__ == "__main__":
    unittest.main()
