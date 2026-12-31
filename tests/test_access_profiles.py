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

    def mode(self, value, **extra):
        with self.client.session_transaction() as sess:
            token = sess.get("access_token", "")
        return self.client.post("/accessibility/display-mode", json=dict(mode=value, **extra),
                                headers={"X-Access-Token": token}).status_code

    def dashboard_mode(self):
        from access_settings import dashboard_preferences
        from app import app
        with self.client.session_transaction() as sess:
            child = sess["user_id"]
        with app.test_request_context():
            from flask import session
            session["user_id"] = child
            return dashboard_preferences()["mode"]

    def test_mode_authorization_validation_and_isolation(self):
        self.assertEqual(self.mode("focus"), 403)
        self.login(4, "Administrator")
        self.read()
        self.assertEqual(self.mode("focus"), 403)
        self.login(1, "Child")
        self.assertEqual(self.dashboard_mode(), "calm")
        self.read()
        for invalid in ("invalid", 0, None, [], {}):
            self.assertEqual(self.mode(invalid), 400)
        self.assertEqual(self.mode("focus", child=2), 400)
        self.assertEqual(self.client.post("/accessibility/display-mode", json={"mode":"focus"}).status_code, 403)
        for value in ("default", "calm", "focus"):
            self.assertEqual(self.mode(value), 200)
            self.assertEqual(self.dashboard_mode(), value)
        self.login(2, "Child")
        self.assertEqual(self.dashboard_mode(), "calm")
        self.login(1, "Child")
        self.assertEqual(self.dashboard_mode(), "focus")

    def test_mode_preserves_settings_and_teacher_choices(self):
        self.login(3, "Teacher")
        url = "/accessibility/child/1"
        values = dict(self.read(url)["values"], volume=23, contrast=1, font_style="OpenDyslexic")
        self.assertEqual(self.save(url, values, choices=4), 200)
        self.login(1, "Child")
        before = self.read()
        self.assertEqual(self.mode("focus"), 200)
        self.assertEqual(self.read(), before)
        self.assertEqual(self.save("/accessibility", dict(values, volume=24)), 200)
        self.assertEqual(self.dashboard_mode(), "focus")
        self.assertEqual(self.read()["choices"], 4)
        self.assertEqual(self.save("/accessibility", dict(values, calm=1)), 200)
        self.assertEqual(self.dashboard_mode(), "calm")

    def test_school_mode_and_malformed_profile(self):
        self.login(4, "Administrator")
        defaults = self.read()["values"]
        self.assertEqual(self.save("/accessibility", dict(defaults, focus=1)), 200)
        self.login(1, "Child")
        self.assertEqual(self.dashboard_mode(), "focus")
        self.read()
        self.assertEqual(self.mode("default"), 200)
        self.assertEqual(self.dashboard_mode(), "default")
        with closing(db.get_db_connection()) as conn, conn:
            conn.execute("UPDATE access_profiles SET config='broken' WHERE child_id=1")
        self.assertEqual(self.dashboard_mode(), "focus")
        self.assertEqual(self.mode("calm"), 503)

    def test_page_filter_is_independent_and_child_specific(self):
        self.login(1, "Child")
        values = self.read()["values"]
        self.assertEqual(values["colour_filter"], "none")
        values.update(theme="dark", contrast=1, palette="protanopia", colour_filter="tritanopia")
        self.assertEqual(self.save("/accessibility", values), 200)
        self.assertEqual(self.mode("calm"), 200)
        self.assertEqual(self.read()["values"], values)
        self.assertEqual(self.save("/accessibility", dict(values, colour_filter="unknown")), 400)
        legacy = values.copy()
        legacy.pop("colour_filter")
        self.assertEqual(self.save("/accessibility", legacy), 200)
        self.assertEqual(self.read()["values"], values)
        self.login(2, "Child")
        self.assertEqual(self.read()["values"]["colour_filter"], "none")

    def test_one_page_filter_and_warm_paper_upgrade(self):
        self.login(1, "Child")
        values = self.read()["values"]
        with closing(db.get_db_connection()) as conn, conn:
            conn.execute("INSERT INTO access_profiles (child_id, config) VALUES (1, ?)",
                         ('{"theme":"soft pastel","speech_enabled":1}',))
        saved = self.read()["values"]
        self.assertEqual(saved["theme"], "warm paper")
        self.assertEqual(saved["speech_enabled"], 1)
        page = self.client.get("/accessibility").text
        self.assertIn('value="warm paper"', page)
        self.assertNotIn('value="soft pastel"', page)
        self.assertNotIn('id="palette"', page)
        self.assertEqual(page.count('id="colour_filter"'), 1)
        for control in ("shortcuts", "next-line", "previous-line", "repeat-line", "preview-home"):
            self.assertIn(f'id="{control}"', page)
        self.assertEqual(self.save("/accessibility", dict(values, theme="soft pastel")), 200)
        self.assertEqual(self.read()["values"]["theme"], "warm paper")
