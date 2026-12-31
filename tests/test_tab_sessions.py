import re
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from dashboards.assignment_service import create_assignment_table
from dashboards.classroom import change_membership, create_classroom_table
from database import db
from progress_tracker.services import create_progress_table


def _extract_hidden(html: bytes, name: str) -> str:
    match = re.search(rf'name="{re.escape(name)}"\s+value="([^"]+)"', html.decode("utf-8"))
    if not match:
        raise AssertionError(f"Missing hidden field {name!r}")
    return match.group(1)


class TabSessionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = patch.object(db, "DATABASE_PATH", Path(directory.name) / "tabs.db")
        path.start()
        self.addCleanup(path.stop)

        from app import app
        from authentication.auth import register_user

        db.create_users_table()
        db.create_accessibility_preferences_table()
        create_classroom_table()
        create_progress_table()
        with closing(db.get_db_connection()) as conn, conn:
            create_assignment_table(conn)

        register_user("Cikgu Aisyah", "123456", "Teacher")
        register_user("Adam", "123456", "Child")
        with closing(db.get_db_connection()) as conn:
            self.teacher_id = conn.execute(
                "SELECT id FROM users WHERE username=?", ("Cikgu Aisyah",)
            ).fetchone()["id"]
            self.child_id = conn.execute(
                "SELECT id FROM users WHERE username=?", ("Adam",)
            ).fetchone()["id"]
        change_membership(self.teacher_id, self.child_id, "link")
        self.client = app.test_client()

    def _login_in_new_tab(self, username: str, password: str = "123456") -> str:
        page = self.client.get("/login")
        tab_id = _extract_hidden(page.data, "tab")
        res = self.client.post(
            "/login",
            data={"username": username, "password": password, "tab": tab_id},
        )
        self.assertEqual(res.status_code, 302)
        self.assertEqual(res.location, f"/dashboard?tab={tab_id}")
        return tab_id

    def test_two_users_same_client_stay_isolated(self):
        t1 = self._login_in_new_tab("Cikgu Aisyah")
        t2 = self._login_in_new_tab("Adam")
        self.assertNotEqual(t1, t2)

        teacher_page = self.client.get(f"/teacher-dashboard?tab={t1}")
        self.assertEqual(teacher_page.status_code, 200)
        self.assertIn(b"Cikgu Aisyah", teacher_page.data)
        self.assertIn(f"tab={t1}".encode(), teacher_page.data)

        child_page = self.client.get(f"/child-dashboard?tab={t2}")
        self.assertEqual(child_page.status_code, 200)
        self.assertIn(b"Adam", child_page.data)
        self.assertIn(f"tab={t2}".encode(), child_page.data)

        # Child tab cannot access teacher dashboard.
        self.assertEqual(self.client.get(f"/teacher-dashboard?tab={t2}").status_code, 403)

        # Teacher tab submits learning goal with its own CSRF token.
        token = _extract_hidden(teacher_page.data, "token")
        goal_res = self.client.post(
            f"/teacher/learning-goal?tab={t1}",
            data={"token": token, "child_id": self.child_id, "learning_goal": "Practice counting"},
        )
        self.assertEqual(goal_res.status_code, 302)
        self.assertEqual(goal_res.location, f"/teacher-dashboard?tab={t1}#students")

        # Child tab fetches accessibility JSON and saves activity completion.
        prefs_res = self.client.get(f"/accessibility?format=json&tab={t2}")
        self.assertEqual(prefs_res.status_code, 200)
        complete_res = self.client.post(
            f"/api/activities/picture_matching/complete?tab={t2}",
            json=dict(
                score=5,
                max_score=5,
                attempts=5,
                correct_count=5,
                incorrect_count=0,
                completion_id="tab-play-1",
            ),
        )
        self.assertEqual(complete_res.status_code, 201)

        # Teacher tab is still logged in as Teacher.
        self.assertEqual(self.client.get(f"/teacher-dashboard?tab={t1}").status_code, 200)

    def test_logout_clears_only_that_tab(self):
        t1 = self._login_in_new_tab("Cikgu Aisyah")
        t2 = self._login_in_new_tab("Adam")

        logout_res = self.client.get(f"/logout?tab={t2}")
        self.assertEqual(logout_res.status_code, 302)
        self.assertEqual(logout_res.location, f"/login?tab={t2}")

        child_after = self.client.get(f"/child-dashboard?tab={t2}")
        self.assertEqual(child_after.status_code, 302)
        self.assertEqual(child_after.location, f"/login?tab={t2}")

        self.assertEqual(self.client.get(f"/teacher-dashboard?tab={t1}").status_code, 200)

    def test_invalid_tab_ids_ignored_and_default_slot_preserved(self):
        for bad in ("../evil", "a", "x" * 20, "bad space"):
            with self.subTest(bad=bad):
                res = self.client.post(
                    "/login",
                    data={"username": "Adam", "password": "123456", "tab": bad},
                )
                self.assertEqual(res.status_code, 302)
                self.assertEqual(res.location, "/dashboard")

        self.assertEqual(self.client.get("/child-dashboard").status_code, 200)

    def test_lru_eviction_caps_slots(self):
        tabs = [self._login_in_new_tab("Adam") for _ in range(7)]
        # Oldest tab (tabs[0]) should be evicted; tabs[1:] remain logged in.
        first_after = self.client.get(f"/child-dashboard?tab={tabs[0]}")
        self.assertEqual(first_after.status_code, 302)
        self.assertEqual(first_after.location, f"/login?tab={tabs[0]}")
        for tab_id in tabs[1:]:
            self.assertEqual(self.client.get(f"/child-dashboard?tab={tab_id}").status_code, 200)
