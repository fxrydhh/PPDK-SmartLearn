import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from database import db


class ProfileTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path = patch.object(db, "DATABASE_PATH", Path(temp.name) / "profiles.db")
        path.start()
        self.addCleanup(path.stop)
        from app import app
        from dashboards.classroom import create_classroom_table
        db.create_users_table()
        db.create_accessibility_preferences_table()
        create_classroom_table()
        with closing(db.get_db_connection()) as conn, conn:
            for i, role in enumerate(["Child", "Child", "Teacher", "Administrator"], 1):
                conn.execute("INSERT INTO users(id,username,role,password_hash) VALUES(?,?,?,?)",
                             (i, str(i), role, "unused"))
            conn.execute("INSERT INTO teacher_children(teacher_id,child_id) VALUES(3,1)")
        self.client = app.test_client()

    def login(self, uid, role):
        with self.client.session_transaction() as sess:
            sess.clear()
            sess.update(user_id=uid, role=role)

    def read(self, url="/accessibility"):
        return self.client.get(url+"?format=json").get_json()

    def save(self, url, values, **extra):
        with self.client.session_transaction() as sess:
            token = sess["access_token"]
        return self.client.post(url, json=dict(values=values, **extra),
                                headers={"X-Access-Token": token}).status_code

    def test_boundaries(self):
        url = "/accessibility/child/1"
        self.login(3, "Teacher")
        values = self.read(url)["values"]
        self.assertEqual(self.save(url, values, choices=4), 200)
        self.assertEqual(self.save("/accessibility/child/2", values), 403)
        self.assertEqual(self.save("/accessibility", values), 403)
        self.login(1, "Child")
        self.assertEqual(self.read()["choices"], 4)
        self.assertEqual(self.save("/accessibility", values, choices=2), 403)
        self.assertEqual(self.client.post("/accessibility", json={"values":values}).status_code, 403)
        self.assertEqual(self.save("/accessibility", dict(values, volume=101)), 400)

    def test_inherited_defaults(self):
        self.login(1, "Child")
        values = self.read()["values"]
        self.assertEqual(self.save("/accessibility", dict(values, speech_rate=.75)), 200)
        self.login(4, "Administrator")
        self.assertEqual(self.save("/accessibility", dict(self.read()["values"], theme="dark")), 200)
        self.login(1, "Child")
        self.assertEqual(self.read()["values"], dict(values, theme="dark", speech_rate=.75))
        self.login(2, "Child")
        self.assertEqual(self.read()["values"], dict(values, theme="dark"))

    def test_editor_control_types_and_saved_values(self):
        from access_settings import FIELDS
        self.login(1, "Child")
        page = self.client.get("/accessibility").get_data(as_text=True)
        values = self.read()["values"]
        for key, (_, options) in FIELDS.items():
            with self.subTest(field=key):
                if key == "volume":
                    control = 'input type="range"'
                elif options in ([0, 1], [1, 0]):
                    control = 'input type="checkbox"'
                else:
                    control = 'select'
                self.assertRegex(page, f'<{control}[^>]* id="{key}"')
                values[key] = options[-1]
        self.assertEqual(self.save("/accessibility", values), 200)
        self.assertEqual(self.read()["values"], values)
