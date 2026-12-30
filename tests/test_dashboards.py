import re
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from database import db
from dashboards.classroom import create_classroom_table, list_children, list_memberships


class DashboardTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = patch.object(db, "DATABASE_PATH", Path(directory.name) / "test.db")
        path.start()
        self.addCleanup(path.stop)

        # Import only after redirecting the application's startup schema creation.
        from app import app
        db.create_users_table()
        create_classroom_table()
        from progress_tracker.services import create_progress_table
        from dashboards.assignment_service import create_assignment_table
        create_progress_table()
        with closing(db.get_db_connection()) as connection, connection:
            create_assignment_table(connection)
        with closing(db.get_db_connection()) as connection, connection:
            connection.executemany(
                "INSERT INTO users (username, role, password_hash) VALUES (?, ?, 'unused')",
                [("admin", "Administrator"), ("alpha", "Teacher"), ("beta", "Teacher"),
                 ("learner1", "Child"), ("learner2", "Child")],
            )
        self.client = app.test_client()

    def login_as(self, user_id):
        with closing(db.get_db_connection()) as connection:
            user = connection.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
        with self.client.session_transaction() as session:
            session.clear()
            session.update(user_id=user_id, role=user["role"], username=user["username"],
                           classroom_token="test-token")

    def link(self, teacher=2, child=4, action="link"):
        return self.client.post("/admin/classroom", data=dict(
            token="test-token", teacher_id=teacher, child_id=child, action=action
        ), follow_redirects=True)

    def goal(self, child, value):
        return self.client.post("/teacher/learning-goal", data=dict(
            token="test-token", child_id=child, learning_goal=value, teacher_id=2
        ), follow_redirects=True)

    def test_empty_dashboard(self):
        self.login_as(2)
        page = self.client.get("/teacher-dashboard")
        self.assertIn(b"Total Students: 0", page.data)
        self.assertIn(b"No children", page.data)
        self.assertNotIn(b"learner1", page.data)
        self.assertNotIn(b"Word Recognition", page.data)

    def test_access(self):
        for url in ("/teacher-dashboard", "/admin-dashboard"):
            self.assertEqual(self.client.get(url).location, "/login")
        self.assertEqual(self.client.post("/admin/classroom").location, "/login")
        self.login_as(4)
        for url in ("/teacher-dashboard", "/admin-dashboard"):
            self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.goal(4, "abc").status_code, 403)
        self.login_as(2)
        self.assertEqual(self.link().status_code, 403)
        self.assertEqual(self.client.post("/admin-delete-user/4").status_code, 403)
        self.assertEqual(self.client.post("/admin-add-user").status_code, 403)
        self.assertEqual(self.client.post("/teacher/learning-goal").status_code, 403)

    def test_classroom_and_profile(self):
        self.login_as(1)
        page = self.link()
        self.assertIn(b"Children: 2", page.data)
        self.assertIn(b"Teachers: 2", page.data)
        self.assertIn(b"Unlink learner1 from alpha", page.data)
        self.assertIn(b"/admin-add-user", page.data)
        self.login_as(2)
        page = self.client.get("/teacher-dashboard")
        self.assertIn(b"Total Students: 1", page.data)
        self.assertIn(b"learner1", page.data)
        self.assertNotIn(b"learner2", page.data)
        self.assertEqual(self.goal(5, "wrong").status_code, 404)
        self.assertIn(b"Learning goal saved", self.goal(4, "Count to ten").data)
        self.goal(4, " ")
        self.goal(4, "x" * 301)
        self.assertIn(b"Count to ten", self.client.get("/teacher-dashboard").data)
        self.login_as(3)
        self.assertEqual(self.goal(4, "overwrite").status_code, 404)
        self.login_as(1)
        self.link()
        self.assertEqual(list_children(2)[0]["learning_goal"], "Count to ten")
        self.link(action="unlink")
        self.login_as(2)
        self.assertEqual(self.goal(4, "after removal").status_code, 404)
        self.assertEqual(list_children(2), [])

    def test_invalid_links(self):
        self.login_as(1)
        for teacher, child in [(4, 2), (1, 4), (2, 3), (2, 99)]:
            self.link(teacher, child)
        self.assertEqual(self.link(child="invalid").status_code, 400)
        self.assertEqual(list_memberships(), [])

    def test_account_deletion_cleans_links(self):
        self.login_as(1)
        self.link()
        page = self.client.post("/admin-delete-user/4", follow_redirects=True)
        self.assertIn(b"Children: 1", page.data)
        self.assertEqual(list_memberships(), [])

    def test_login_and_rendered_forms(self):
        from werkzeug.security import generate_password_hash
        with closing(db.get_db_connection()) as connection, connection:
            connection.execute("UPDATE users SET password_hash = ? WHERE id IN (1, 2)",
                               (generate_password_hash("synthetic"),))

        def login_token(username):
            page = self.client.post("/login", data=dict(username=username, password="synthetic"),
                                    follow_redirects=True)
            return re.search(rb'name="token" value="([a-f0-9]+)"', page.data)[1].decode()

        token = login_token("admin")
        page = self.client.post("/admin/classroom", data=dict(
            teacher_id=2, child_id=4, action="link", token=token
        ), follow_redirects=True)
        self.assertIn(b"Classroom updated", page.data)
        self.client.get("/logout")
        token = login_token("alpha")
        page = self.client.post("/teacher/learning-goal", data=dict(
            child_id=4, learning_goal="Match shapes", token=token
        ), follow_redirects=True)
        self.assertIn(b"Match shapes", page.data)
        self.client.get("/logout")
        self.assertEqual(self.client.get("/teacher-dashboard").location, "/login")
