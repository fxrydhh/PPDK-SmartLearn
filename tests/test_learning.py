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

    def token_for(self, page):
        self.assertEqual(self.client.get(page).status_code, 200)
        with self.client.session_transaction() as sess:
            return sess["classroom_token"]

    def test_matching_prompts_keep_the_clue_anonymous(self):
        for audio, prompt in ((False, "Find the matching picture"), (True, "Find the matching sound")):
            for item in picture_matching.build_rounds(audio_only=audio):
                self.assertEqual(item["prompt"], prompt)
                self.assertIn(item["answer_id"], [choice["id"] for choice in item["choices"]])

    def test_reader_controls_on_learner_pages(self):
        self.login_as(2)
        for url in ("/child-dashboard", "/accessibility", "/activities/picture_matching",
                    "/activities/number_counting"):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                for control in ("toggle-hover-reading", "reader-hint", "reading-progress"):
                    self.assertEqual(response.text.count(f'id="{control}"'), 1)
                self.assertIn("accessibility.js", response.text)

    def test_dashboard_fallback_art_and_unavailable_data(self):
        import sqlite3
        self.login_as(2)
        activity = dict(id="story", base="new_type", title="My Story",
                        description="Choose a book.", round_count=2)
        with patch("app.list_activities", return_value=[activity]), \
                patch("app.get_child_dashboard_data", side_effect=sqlite3.OperationalError), \
                patch("access_settings.get_db_connection", side_effect=sqlite3.OperationalError), \
                self.assertLogs("app", level="ERROR"):
            page = self.client.get("/child-dashboard")
        self.assertEqual(page.status_code, 200)
        self.assertIn('href="/activities/story"', page.text)
        self.assertIn('data-kind="new_type"', page.text)
        self.assertIn('fill="#e4dcff"', page.text)
        self.assertIn("Progress is unavailable", page.text)
        self.assertIn("Using Calm", page.text)

    def test_assignment_completion_report_and_replay(self):
        import re
        self.login_as(1)
        form = dict(token=self.token_for("/teacher-dashboard"), child_id=2,
                    activity_id="picture_matching")
        post = self.client.post
        self.assertEqual(post("/teacher/assignments", data=dict(form, child_id=3)).status_code, 403)
        self.assertEqual(post("/teacher/assignments", data=dict(form, activity_id="bad")).status_code, 400)
        self.assertEqual(post("/teacher/assignments", data=form).status_code, 302)
        self.assertEqual(self.client.get("/teacher/reports/3").status_code, 404)
        self.assertIn(b"No attempts yet", self.client.get("/teacher/reports/2").data)
        self.login_as(2)
        self.assertEqual(self.client.get("/teacher/reports/2").status_code, 403)
        self.assertIn("picture_matching", self.client.get("/api/child/progress").json["assigned_activity_ids"])
        self.assertIn(b"Assigned by Teacher", self.client.get("/child-dashboard").data)
        page = self.client.get("/activities/picture_matching")
        key = re.search(rb'data-play="([^"]+)"', page.data)[1].decode()
        result = dict(score=4, max_score=5, correct_count=5, incorrect_count=1,
                      attempts=6, completion_id=key, child_id=2)
        url = "/api/activities/picture_matching/complete"
        first = post(url, json=result)
        self.assertEqual(first.status_code, 201)
        self.assertEqual(first.json["record"]["stars_earned"], 3)
        self.assertEqual(post(url, json=result).json["record"], first.json["record"])
        self.assertEqual(post(url, json=dict(result, score=5)).status_code, 400)
        history = self.client.get("/api/progress/history").json
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["score"], 80)
        self.assertEqual(history[0]["incorrect_count"], 1)
        self.login_as(1)
        report = self.client.get("/teacher/reports/2").data
        for field in (b"Picture Matching", b"80.0%", b"4/5", b"3 stars", b"5 / 1"):
            self.assertIn(field, report)
        self.login_as(2)
        again = post(url, json=dict(result, completion_id="new-play")).json["summary"]
        self.assertEqual((again["completed_count"], again["total_stars"]), (2, 3))

    def test_concurrent_retries(self):
        from concurrent.futures import ThreadPoolExecutor
        from progress_tracker.services import save_progress, get_child_progress

        def retry(_):
            return save_progress(2, "number_counting", 3, 5, completion_id="same-play")

        with ThreadPoolExecutor(max_workers=4) as pool:
            saved = list(pool.map(retry, range(8)))
        self.assertEqual(len({row["progress_id"] for row in saved}), 1)
        self.assertEqual(len(get_child_progress(2)), 1)

    def test_legacy_import_twice(self):
        from progress_tracker.services import save_progress, get_child_progress
        save_progress(2, "number_counting", 2, 5)
        with closing(db.get_db_connection()) as conn, conn:
            conn.execute("""CREATE TABLE activity_results AS SELECT 1 AS id, 2 AS child_id,
                'picture_matching' AS activity_id, 0 AS score, 5 AS max_score, 10 AS attempts,
                5 AS correct_count, 5 AS incorrect_count, 1 AS stars_earned,
                'Completed' AS status, '2025-01-01' AS completed_at""")
        create_progress_table()
        create_progress_table()
        rows = get_child_progress(2)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[-1]["score"], 0)
        self.assertEqual(rows[-1]["incorrect_count"], 5)
        self.assertEqual(rows[-1]["completed_at"], "2025-01-01")

    def test_admin_content(self):
        from learning.activity_manager import create_content_table
        with closing(db.get_db_connection()) as conn, conn:
            create_content_table(conn)
        self.login_as(4)
        form = dict(token=self.token_for("/admin-dashboard"), base="picture_matching",
                    title="Practice", description="Match pairs", instruction="Pick one", count=3)
        self.assertEqual(self.client.post("/admin/content", data=form).status_code, 302)
        invalid = dict(form, base="number_counting", count=10)
        self.assertEqual(self.client.post("/admin/content", data=invalid).status_code, 400)
        item = next(a for a in list_activities() if a["title"] == "Practice")
        form.update(activity_id=item["id"], title="More practice")
        self.assertEqual(self.client.post("/admin/content", data=form).status_code, 302)
        self.login_as(1)
        form["token"] = self.token_for("/teacher-dashboard")
        self.assertEqual(self.client.post("/admin/content", data=form).status_code, 403)
        self.assertIn(b"More practice", self.client.get("/teacher-dashboard").data)
        self.login_as(2)
        self.assertIn(b"More practice", self.client.get("/activities/" + item["id"]).data)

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
