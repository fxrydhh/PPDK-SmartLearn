import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from werkzeug.security import generate_password_hash

from access_settings import TEACHER_DEFAULT, ensure_access_tables
from dashboards.assignment_service import create_assignment_table
from dashboards.classroom import change_membership, create_classroom_table
from database import db
from learning import number_counting, picture_matching
from learning.activity_manager import build_activity_session, create_content_table
from progress_tracker.services import create_progress_table


class TeacherAccessibilityAndUITests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = patch.object(db, "DATABASE_PATH", Path(directory.name) / "teacher_a11y.db")
        path.start()
        self.addCleanup(path.stop)

        from app import app

        db.create_users_table()
        db.create_accessibility_preferences_table()
        create_classroom_table()
        create_progress_table()
        with closing(db.get_db_connection()) as conn, conn:
            create_assignment_table(conn)
            create_content_table(conn)
            ensure_access_tables(conn)
            pw = generate_password_hash("synthetic")
            conn.executemany(
                "INSERT INTO users (id, username, role, password_hash) VALUES (?, ?, ?, ?)",
                [
                    (1, "teacher1", "Teacher", pw),
                    (2, "child1", "Child", pw),
                    (3, "child2", "Child", pw),
                    (4, "admin1", "Administrator", pw),
                ],
            )
        change_membership(1, 2, "link")
        self.client = app.test_client()

    def login_as(self, username, password="synthetic"):
        res = self.client.post("/login", data={"username": username, "password": password})
        self.assertEqual(res.status_code, 302)

    def get_token(self, url="/teacher/accessibility"):
        self.assertEqual(self.client.get(url).status_code, 200)
        with self.client.session_transaction() as sess:
            return sess["access_token"]

    def post_settings(self, url, values, token=None, **extra):
        if token is None:
            token = self.get_token(url)
        return self.client.post(
            url,
            json={"values": values, **extra},
            headers={"X-Access-Token": token},
        )

    def test_teacher_personal_accessibility_auth_and_persistence(self):
        self.assertEqual(self.client.get("/teacher/accessibility").status_code, 302)
        self.assertEqual(self.client.get("/teacher/accessibility?format=json").status_code, 401)
        self.assertEqual(self.client.post("/teacher/accessibility", json={}).status_code, 401)

        for name in ("child1", "admin1"):
            self.login_as(name)
            self.assertEqual(self.client.get("/teacher/accessibility").status_code, 403)
            self.client.get("/logout")

        self.login_as("teacher1")
        data = self.client.get("/teacher/accessibility?format=json").get_json()
        self.assertEqual(data["values"], TEACHER_DEFAULT)
        self.assertEqual(data["values"]["speech_enabled"], 1)
        self.assertEqual(data["values"]["hover_reading"], 1)

        self.assertEqual(
            self.client.post("/teacher/accessibility", json={"values": data["values"]}).status_code,
            403,
        )

        updated = dict(
            data["values"],
            font_size="large",
            contrast=1,
            motion=1,
            lines="2",
            spacing="wide",
            buttons="extra large",
            simplified_layout=1,
            speech_enabled=0,
            hover_reading=0,
        )
        res = self.post_settings("/teacher/accessibility", updated)
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.get_json()["saved"])

        # Persists across logout and login
        self.client.get("/logout")
        self.login_as("teacher1")
        reloaded = self.client.get("/teacher/accessibility?format=json").get_json()
        self.assertEqual(reloaded["values"], updated)

        # Reset back to defaults
        reset_res = self.post_settings("/teacher/accessibility", reloaded["defaults"])
        self.assertEqual(reset_res.status_code, 200)
        after_reset = self.client.get("/teacher/accessibility?format=json").get_json()
        self.assertEqual(after_reset["values"], TEACHER_DEFAULT)

    def test_teacher_and_student_settings_are_independent(self):
        self.login_as("teacher1")
        t_values = self.client.get("/teacher/accessibility?format=json").get_json()["values"]
        t_updated = dict(t_values, font_size="extra large", contrast=1, hover_reading=0)
        self.assertEqual(self.post_settings("/teacher/accessibility", t_updated).status_code, 200)

        # Linked student remains at default values (reading controls & hover reading ON)
        c_data = self.client.get("/accessibility/child/2?format=json").get_json()
        self.assertEqual(c_data["values"]["font_size"], "medium")
        self.assertEqual(c_data["values"]["contrast"], 0)
        self.assertEqual(c_data["values"]["speech_enabled"], 1)
        self.assertEqual(c_data["values"]["hover_reading"], 1)

        # Teacher updates student settings and learning preferences
        c_updated = dict(c_data["values"], font_size="large", simplified_layout=1, speech_enabled=0)
        self.assertEqual(
            self.post_settings(
                "/accessibility/child/2",
                c_updated,
                choices=4,
                difficulty="easy",
                duration="short",
            ).status_code,
            200,
        )

        # Teacher's own settings remain untouched
        t_after = self.client.get("/teacher/accessibility?format=json").get_json()["values"]
        self.assertEqual(t_after, t_updated)

        # Unlinked student cannot be read or modified by teacher
        self.assertEqual(self.client.get("/accessibility/child/3?format=json").status_code, 403)

    def test_student_learning_preferences_validation_and_activity_integration(self):
        self.login_as("teacher1")
        c_data = self.client.get("/accessibility/child/2?format=json").get_json()
        token = c_data["token"]

        self.assertEqual(
            self.post_settings("/accessibility/child/2", c_data["values"], token=token, difficulty="impossible").status_code,
            400,
        )
        self.assertEqual(
            self.post_settings("/accessibility/child/2", c_data["values"], token=token, duration="forever").status_code,
            400,
        )

        self.assertEqual(
            self.post_settings(
                "/accessibility/child/2",
                c_data["values"],
                token=token,
                difficulty="easy",
                duration="short",
            ).status_code,
            200,
        )

        dash = self.client.get("/teacher-dashboard").get_data(as_text=True)
        self.assertIn("Difficulty: Easy", dash)
        self.assertIn("Duration: Short", dash)

        self.client.get("/logout")
        self.login_as("child1")
        child_data = self.client.get("/accessibility?format=json").get_json()
        self.assertEqual(child_data["difficulty"], "easy")
        self.assertEqual(child_data["duration"], "short")
        self.assertEqual(
            self.post_settings("/accessibility", child_data["values"], difficulty="challenging").status_code,
            403,
        )
        self.assertEqual(
            self.post_settings("/accessibility", child_data["values"], duration="extended").status_code,
            403,
        )

        # Display mode update must preserve difficulty and duration
        mode_res = self.client.post(
            "/accessibility/display-mode",
            json={"mode": "focus"},
            headers={"X-Access-Token": child_data["token"]},
        )
        self.assertEqual(mode_res.status_code, 200)
        after_mode = self.client.get("/accessibility?format=json").get_json()
        self.assertEqual(after_mode["difficulty"], "easy")
        self.assertEqual(after_mode["duration"], "short")

        play_page = self.client.get("/activities/picture_matching").get_data(as_text=True)
        self.assertIn("Round 1 of 3", play_page)
        self.assertIn("Difficulty: Easy", play_page)
        self.assertEqual(
            self.client.post(
                "/api/activities/picture_matching/complete",
                json=dict(score=5, max_score=5, attempts=5, correct_count=5, incorrect_count=0, completion_id="bad-len"),
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                "/api/activities/picture_matching/complete",
                json=dict(score=3, max_score=3, attempts=3, correct_count=3, incorrect_count=0, completion_id="short-ok"),
            ).status_code,
            201,
        )

        pm_easy = picture_matching.build_rounds(3, difficulty="easy")
        self.assertEqual(len(pm_easy), 3)
        self.assertTrue(all(len(r["choices"]) == 3 for r in pm_easy))

        nc_easy = number_counting.build_rounds(3, difficulty="easy")
        self.assertTrue(all(1 <= r["target_count"] <= 5 and len(r["choices"]) == 3 for r in nc_easy))

        ext_rounds = build_activity_session("picture_matching", difficulty="challenging", duration="extended")
        self.assertEqual(len(ext_rounds), 7)

    def test_pages_render_reader_controls_skip_link_and_access_url(self):
        self.login_as("teacher1")
        for url, expected_access in (
            ("/teacher-dashboard", 'data-access-url="/teacher/accessibility"'),
            ("/teacher/reports/2", 'data-access-url="/teacher/accessibility"'),
            ("/teacher/accessibility", 'data-access-url="/teacher/accessibility"'),
            ("/accessibility/child/2", 'data-access-url="/teacher/accessibility"'),
        ):
            with self.subTest(url=url):
                html = self.client.get(url).get_data(as_text=True)
                self.assertIn(expected_access, html)
                self.assertIn('class="skip-link"', html)
                for control_id in (
                    'id="read-page"',
                    'id="pause-reading"',
                    'id="stop-reading"',
                    'id="toggle-hover-reading"',
                    'id="reading-progress"',
                ):
                    self.assertIn(control_id, html)
                self.assertIn("accessibility.js", html)

        self.client.get("/logout")
        self.login_as("admin1")
        admin_html = self.client.get("/admin-dashboard").get_data(as_text=True)
        self.assertIn("learning-world", admin_html)
        self.assertIn('data-access-url="/accessibility"', admin_html)
        self.assertIn('class="skip-link"', admin_html)
        self.assertIn('id="toggle-hover-reading"', admin_html)
        self.assertIn("accessibility.js", admin_html)
        self.assertIn("/admin-add-user", admin_html)
        self.assertIn("/admin/content", admin_html)
        self.assertIn("/admin/classroom", admin_html)

        self.client.get("/logout")
        self.login_as("child1")
        for url in ("/child-dashboard", "/activities/picture_matching", "/accessibility"):
            with self.subTest(url=url):
                html = self.client.get(url).get_data(as_text=True)
                self.assertIn('data-access-url="/accessibility"', html)
                self.assertIn('class="skip-link"', html)
                self.assertIn('id="toggle-hover-reading"', html)
                self.assertIn("accessibility.js", html)

    def test_admin_audit_logs_recorded_and_rendered(self):
        # Failed login logs username without leaking password
        self.client.post("/login", data={"username": "admin1", "password": "wrong-secret-password"})
        self.login_as("admin1")

        # Create and delete a user
        self.client.post("/admin-add-user", data={"username": "tempkid", "password": "synthetic-password", "role": "Child"})
        with closing(db.get_db_connection()) as conn:
            temp_id = conn.execute("SELECT id FROM users WHERE username='tempkid'").fetchone()["id"]
        self.client.post(f"/admin-delete-user/{temp_id}")

        # Classroom link
        admin_html = self.client.get("/admin-dashboard").get_data(as_text=True)
        import re
        token = re.search(r'name="token" value="([a-f0-9]+)"', admin_html).group(1)
        self.client.post("/admin/classroom", data={"token": token, "teacher_id": 1, "child_id": 3, "action": "link"})

        # Update school accessibility defaults
        defaults = self.client.get("/accessibility?format=json").get_json()["values"]
        self.assertEqual(self.post_settings("/accessibility", defaults).status_code, 200)

        logs = db.get_recent_audit_logs()
        actions = [row["action"] for row in logs]
        self.assertEqual(actions[0], "Update accessibility")
        for expected in ("Classroom link", "Delete user", "Create user", "Login", "Login failed"):
            self.assertIn(expected, actions)

        page = self.client.get("/admin-dashboard").get_data(as_text=True)
        self.assertIn('id="audit-logs"', page)
        self.assertIn("Update accessibility", page)
        self.assertIn("Created tempkid (Child)", page)
        self.assertNotIn("wrong-secret-password", page)
        self.assertNotIn("synthetic-password", page)


if __name__ == "__main__":
    unittest.main()
