import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from database import db

URL = "/api/accessibility-preferences"


class AccessibilityTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = patch.object(db, "DATABASE_PATH", Path(directory.name) / "test.db")
        path.start()
        self.addCleanup(path.stop)
        from app import app
        db.create_users_table()
        db.create_accessibility_preferences_table()
        self.client = app.test_client()

    def register(self, name, role="Child"):
        data = dict(username=name, password="synthetic", role=role)
        # Public registration redirects to login. Provision the temporary account directly.
        from authentication.auth import register_user
        created, message = register_user(name, data["password"], role)
        self.assertTrue(created, message)
        self.assertEqual(self.client.post("/login", data=data).location, "/dashboard")
        return data

    def test_save_reload_and_account_isolation(self):
        login = self.register("first")
        defaults = self.client.get(URL).get_json()
        self.assertEqual(defaults["speech_rate"], 1.0)
        settings = dict(defaults, font_style="arial", font_size="large", theme="dark",
                        speech_enabled=1, word_highlighting=1, simplified_layout=1,
                        speech_rate=1.6)
        self.assertEqual(self.client.post(URL, json=settings).status_code, 200)
        self.client.get("/logout")
        self.register("second")
        self.assertEqual(self.client.get(URL).get_json(), defaults)
        self.client.get("/logout")
        self.client.post("/login", data=login)
        self.assertEqual(self.client.get(URL).get_json(), settings)
        self.client.post(URL, json=defaults)
        self.assertEqual(self.client.get(URL).get_json(), defaults)

    def test_invalid_rate_does_not_overwrite_settings(self):
        self.register("reader")
        defaults = self.client.get(URL).get_json()
        for rate in [None, True, "fast", 0.4, 2.1, 1.25]:
            with self.subTest(rate=rate):
                result = self.client.post(URL, json=dict(defaults, speech_rate=rate))
                self.assertEqual(result.status_code, 400)
        self.assertEqual(self.client.get(URL).get_json(), defaults)

    def test_access(self):
        for expected in [401, 403]:
            if expected == 403:
                self.register("teacher", "Teacher")
            self.assertEqual(self.client.get(URL).status_code, expected)
            self.assertEqual(self.client.post(URL, json={}).status_code, expected)

    def test_migrate_existing_child_without_losing_theme(self):
        self.register("existing")
        with closing(db.get_db_connection()) as conn, conn:
            conn.execute("UPDATE accessibility_preferences SET theme = 'dark'")
            conn.execute("ALTER TABLE accessibility_preferences DROP COLUMN speech_rate")
        db.ensure_speech_rate_column()
        db.ensure_speech_rate_column()
        settings = self.client.get(URL).get_json()
        self.assertEqual(settings["theme"], "dark")
        self.assertEqual(settings["speech_rate"], 1.0)
