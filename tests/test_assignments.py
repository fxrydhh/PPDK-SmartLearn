import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from dashboards import assignment_service as service
from dashboards.classroom import change_membership, create_classroom_table
from database import db


class AssignmentTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = patch.object(db, "DATABASE_PATH", Path(directory.name) / "assignments.db")
        path.start()
        self.addCleanup(path.stop)
        db.create_users_table()
        create_classroom_table()
        self.conn = db.get_db_connection()
        self.addCleanup(self.conn.close)
        with self.conn:
            service.create_assignment_table(self.conn)
            self.conn.executemany(
                "INSERT INTO users(username, role, password_hash) VALUES (?, ?, 'unused')",
                [("t1", "Teacher"), ("t2", "Teacher"), ("c1", "Child"),
                 ("c2", "Child"), ("admin", "Administrator")],
            )
        for teacher, child in [(1, 3), (1, 4), (2, 4)]:
            change_membership(teacher, child, "link")
        self.catalogue = {7, "7", "example"}

    def assign(self, teacher, child, activity):
        with self.conn:
            return service.create_assignment(
                self.conn, teacher, child, activity,
                is_assignable=self.catalogue.__contains__,
            )

    def test_persistence_scope_and_order(self):
        self.assertEqual(service.get_teacher_assignments(self.conn, 1), [])
        self.assertEqual(service.get_child_assignments(self.conn, 4), [])
        first = self.assign(1, 3, 7)
        second = self.assign(1, 4, "7")
        third = self.assign(2, 4, "example")
        with closing(db.get_db_connection()) as reopened:
            teacher = service.get_teacher_assignments(reopened, 1)
            child = service.get_child_assignments(reopened, 4)
            self.assertEqual([r["id"] for r in teacher], [second, first])
            self.assertEqual([r["id"] for r in child], [third, second])
            self.assertEqual([r["activity_id"] for r in teacher], ["7", 7])
            self.assertTrue(all(r["assigned_at"] for r in child))

    def test_reject_invalid_activities_and_accounts(self):
        for activity in [None, True, 0, -1, 2**63, "  ", "unknown", 8, []]:
            with self.subTest(activity=activity), self.assertRaises(ValueError):
                self.assign(1, 3, activity)
        for account in [True, 0, "1", 2**63]:
            with self.assertRaises(ValueError):
                self.assign(account, 3, 7)
        self.assertEqual(service.get_teacher_assignments(self.conn, 1), [])

    def test_authorization(self):
        for teacher, child in [(2, 3), (3, 1), (5, 3), (1, 5), (1, 99)]:
            with self.assertRaises(PermissionError):
                self.assign(teacher, child, 7)
        with self.assertRaises(PermissionError):
            service.get_child_assignments(self.conn, 1)
        with self.assertRaises(PermissionError):
            service.get_teacher_assignments(self.conn, 3)

    def test_catalogue_extension_and_withdrawal(self):
        self.catalogue.add("new-type")
        self.assign(1, 3, "new-type")
        self.catalogue.remove("new-type")
        with self.assertRaises(ValueError):
            self.assign(1, 3, "new-type")
        self.assertEqual(service.get_child_assignments(self.conn, 3)[0]["activity_id"],
                         "new-type")

    def test_unlink_removes_only_that_pairs_assignments(self):
        self.assign(1, 4, "example")
        kept = self.assign(2, 4, 7)
        change_membership(1, 4, "unlink")
        self.assertEqual(service.get_teacher_assignments(self.conn, 1), [])
        self.assertEqual([r["id"] for r in service.get_child_assignments(self.conn, 4)],
                         [kept])
        with self.assertRaises(PermissionError):
            self.assign(1, 4, 7)
