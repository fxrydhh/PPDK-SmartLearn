import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from dashboards import assignment_service
from dashboards.classroom import change_membership, create_classroom_table
from database import db
from learning import (
    create_progress_table,
    get_activity,
    get_child_dashboard_data,
    is_assignable,
    list_activities,
)
from learning import number_counting, picture_matching


class LearningActivityTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = patch.object(db, "DATABASE_PATH", Path(directory.name) / "learning.db")
        path.start()
        self.addCleanup(path.stop)

        from app import app

        db.create_users_table()
        db.create_accessibility_preferences_table()
        create_classroom_table()
        create_progress_table()
        with closing(db.get_db_connection()) as conn, conn:
            conn.executemany(
                "INSERT INTO users (username, role, password_hash) VALUES (?, ?, 'unused')",
                [("t1", "Teacher"), ("c1", "Child"), ("c2", "Child"), ("a1", "Administrator")],
            )
            assignment_service.create_assignment_table(conn)
        change_membership(1, 2, "link")
        self.client = app.test_client()

    def login_as(self, user_id):
        with closing(db.get_db_connection()) as conn:
            user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        with self.client.session_transaction() as sess:
            sess.clear()
            sess.update(user_id=user_id, username=user["username"], role=user["role"])

    def test_catalogue_and_assignment_service_integration(self):
        ids = [item["id"] for item in list_activities()]
        self.assertIn("picture_matching", ids)
        self.assertIn("number_counting", ids)
        self.assertTrue(is_assignable("picture_matching"))
        self.assertFalse(is_assignable("does_not_exist"))
        self.assertIsNone(get_activity("does_not_exist"))

        with closing(db.get_db_connection()) as conn, conn:
            aid = assignment_service.create_assignment(
                conn, 1, 2, "number_counting", is_assignable=is_assignable
            )
        self.assertGreater(aid, 0)
        dashboard = get_child_dashboard_data(2)
        self.assertIn("number_counting", dashboard["assigned_activity_ids"])

    def test_round_generators(self):
        item_ids = [item["id"] for item in picture_matching.ITEMS]
        self.assertGreaterEqual(len(item_ids), 20)
        self.assertEqual(len(item_ids), len(set(item_ids)))
        pm_rounds = picture_matching.build_rounds(5)
        self.assertEqual(len(pm_rounds), 5)
        for rnd in pm_rounds:
            choice_ids = [c["id"] for c in rnd["choices"]]
            self.assertEqual(len(set(choice_ids)), 4)
            self.assertIn(rnd["answer_id"], choice_ids)

        nc_rounds = number_counting.build_rounds(5)
        self.assertEqual(len(nc_rounds), 5)
        for rnd in nc_rounds:
            choice_ids = [c["id"] for c in rnd["choices"]]
            self.assertEqual(len(set(choice_ids)), 4)
            self.assertIn(rnd["answer_id"], choice_ids)
            self.assertTrue(1 <= rnd["target_count"] <= 9)

    def test_access_control(self):
        self.assertEqual(self.client.get("/activities/picture_matching").location, "/login")
        self.assertEqual(self.client.get("/api/child/progress").status_code, 401)
        self.assertEqual(
            self.client.post("/api/activities/picture_matching/complete", json={}).status_code,
            401,
        )

        for non_child in (1, 4):
            self.login_as(non_child)
            self.assertEqual(self.client.get("/activities/picture_matching").status_code, 403)
            self.assertEqual(self.client.get("/api/child/progress").status_code, 403)
            self.assertEqual(
                self.client.post("/api/activities/picture_matching/complete", json={}).status_code,
                403,
            )

    def test_completion_persistence_minimum_star_and_isolation(self):
        self.login_as(2)
        page = self.client.get("/child-dashboard")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"Picture Matching", page.data)
        self.assertIn(b"Number Counting", page.data)
        self.assertEqual(self.client.get("/activities/unknown").status_code, 404)
        self.assertEqual(self.client.get("/activities/picture_matching").status_code, 200)
        self.assertEqual(self.client.get("/activities/number_counting").status_code, 200)

        # Even a low first-try score earns at least 1 star on completion.
        low = self.client.post(
            "/api/activities/picture_matching/complete",
            json=dict(score=0, max_score=5, attempts=10, correct_count=5, incorrect_count=5),
        )
        self.assertEqual(low.status_code, 201)
        self.assertEqual(low.get_json()["record"]["stars_earned"], 1)

        perfect = self.client.post(
            "/api/activities/number_counting/complete",
            json=dict(score=5, max_score=5, attempts=5, correct_count=5, incorrect_count=0),
        )
        self.assertEqual(perfect.status_code, 201)
        self.assertEqual(perfect.get_json()["record"]["stars_earned"], 3)

        summary = self.client.get("/api/child/progress").get_json()
        self.assertEqual(summary["completed_count"], 2)
        self.assertEqual(summary["total_stars"], 4)
        badge_ids = {b["id"] for b in summary["badges"]}
        self.assertTrue({"first_activity", "picture_matcher", "number_counter"}.issubset(badge_ids))

        # Second child account stays completely isolated.
        self.login_as(3)
        other = self.client.get("/api/child/progress").get_json()
        self.assertEqual(other["completed_count"], 0)
        self.assertEqual(other["total_stars"], 0)

    def test_invalid_completion_payloads_rejected(self):
        self.login_as(2)
        self.assertEqual(
            self.client.post(
                "/api/activities/unknown/complete",
                json=dict(score=5, max_score=5, attempts=5, correct_count=5, incorrect_count=0),
            ).status_code,
            404,
        )
        for bad in (
            dict(score=True, max_score=5, attempts=5, correct_count=5, incorrect_count=0),
            dict(score=6, max_score=5, attempts=5, correct_count=5, incorrect_count=0),
            dict(score=1, max_score=0, attempts=1, correct_count=1, incorrect_count=0),
            dict(score=1, max_score=5, attempts=0, correct_count=1, incorrect_count=0),
        ):
            with self.subTest(bad=bad):
                res = self.client.post("/api/activities/picture_matching/complete", json=bad)
                self.assertEqual(res.status_code, 400)


if __name__ == "__main__":
    unittest.main()
