
import time
import unittest
import tempfile

from pathlib import Path
from unittest.mock import patch
from contextlib import closing

from database import db

from progress_tracker.services import (
    create_progress_table,
    get_child_progress,
    get_progress_summary
)


class ScalabilityTests(unittest.TestCase):

    def test_large_dataset_performance(self):

        dataset_sizes = [100, 1000, 5000, 10000]

        for size in dataset_sizes:

            with self.subTest(records=size):

                with tempfile.TemporaryDirectory() as directory:

                    test_db = Path(directory) / "scalability.db"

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

                            records = [
                                (
                                    1,
                                    "picture_matching",
                                    8,
                                    10,
                                    80.0,
                                    1,
                                    "Completed"
                                )
                                for _ in range(size)
                            ]

                            conn.executemany(
                                """
                                INSERT INTO learning_progress
                                (
                                    child_id,
                                    activity_id,
                                    correct_answers,
                                    total_questions,
                                    score,
                                    attempts,
                                    status
                                )
                                VALUES (?, ?, ?, ?, ?, ?, ?)
                                """,
                                records
                            )

                            conn.commit()

                        history_times = []
                        summary_times = []

                        for _ in range(20):

                            start = time.perf_counter()
                            history = get_child_progress(1)
                            end = time.perf_counter()

                            history_times.append(
                                (end - start) * 1000
                            )

                            start = time.perf_counter()
                            summary = get_progress_summary(1)
                            end = time.perf_counter()

                            summary_times.append(
                                (end - start) * 1000
                            )

                        history_average = (
                            sum(history_times) / len(history_times)
                        )

                        summary_average = (
                            sum(summary_times) / len(summary_times)
                        )

                        print(f"\nDataset size: {size} records")
                        print(f"Average history retrieval: {history_average:.6f} ms")
                        print(f"Average summary retrieval: {summary_average:.6f} ms")
                        print(f"Slowest history retrieval: {max(history_times):.6f} ms")
                        print(f"Slowest summary retrieval: {max(summary_times):.6f} ms")

                        self.assertEqual(len(history), size)
                        self.assertEqual(summary["total_submissions"], size)
                        self.assertEqual(summary["completed_activities"], 1)
                        self.assertEqual(summary["average_score"], 80.0)
                        self.assertEqual(summary["total_stars"], 3)

                        self.assertLess(history_average, 100)
                        self.assertLess(summary_average, 100)


if __name__ == "__main__":
    unittest.main()
