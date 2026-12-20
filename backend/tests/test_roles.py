"""Account levels: loan approval, permission checks and who may change roles.

Run from the repository root: python -m unittest discover -s backend/tests -v
"""
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.pop("DATABASE_URL_PATH", None)
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["SMTP_HOST"] = ""  # never send real email

from fastapi import HTTPException
from database import Base, engine, SessionLocal
from auth import get_admin_user, get_developer_user, get_unlocked_user
import models
import schemas
from routers import admin, loans


class RoleTests(unittest.TestCase):
    def setUp(self):
        Base.metadata.create_all(engine)
        self.db = SessionLocal()
        self.users = {role: models.User(email=f"{role}@example.com", password_hash="x", role=role)
                      for role in models.ROLES}
        self.db.add_all(self.users.values())
        self.db.add(models.LockerCode(locker="top", code="1234"))
        self.db.commit()

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(engine)

    def loan_status(self, role, loan_type):
        loan = loans.create_loan(
            schemas.LoanCreate(lockers=["top"], days=1, loan_type=loan_type, trip=schemas.TripDetails(location="Dalkey", partners="Sam", climbing=["trad"])), self.db, self.users[role])
        return loan.status, bool(loan.locker_codes)

    def test_each_level_approves_the_right_loan_types(self):
        expected = {
            "manual": ("pending_review", "pending_review"),
            "auto_twall": ("active", "pending_review"),
            "auto": ("active", "active"),
            "admin": ("active", "active"),
            "developer": ("active", "active"),
        }
        for role, (twall, outdoor) in expected.items():
            with self.subTest(role=role):
                self.assertEqual(self.loan_status(role, "twall"), (twall, twall == "active"))
                self.assertEqual(self.loan_status(role, "standard"), (outdoor, outdoor == "active"))

    def test_permission_checks(self):
        self.assertTrue(self.users["admin"].is_admin)
        self.assertTrue(self.users["developer"].is_admin)
        for role in ("manual", "auto_twall", "auto"):
            with self.assertRaises(HTTPException):
                get_admin_user(self.users[role])
        with self.assertRaises(HTTPException):
            get_developer_user(self.users["admin"])
        self.assertIs(get_developer_user(self.users["developer"]), self.users["developer"])

    def test_locked_user_blocked_only_from_changing_loans(self):
        user = self.users["auto"]
        user.is_locked = True
        with self.assertRaises(HTTPException):
            get_unlocked_user(user)
        # Viewing and returning use the plain login check, which allows locked users.
        self.assertEqual(loans.my_loans(self.db, user), [])

    def set_role(self, by, target, role):
        return admin.set_role(self.users[target].id, schemas.RoleUpdate(role=role), self.db, self.users[by])

    def test_admin_can_change_member_levels(self):
        self.assertEqual(self.set_role("admin", "manual", "auto").role, "auto")
        self.assertEqual(self.set_role("admin", "auto", "admin").role, "admin")

    def test_only_developers_grant_or_remove_developer(self):
        with self.assertRaises(HTTPException):
            self.set_role("admin", "manual", "developer")
        with self.assertRaises(HTTPException):
            self.set_role("admin", "developer", "manual")
        self.assertEqual(self.set_role("developer", "manual", "developer").role, "developer")

    def test_nobody_changes_or_locks_themselves(self):
        with self.assertRaises(HTTPException):
            self.set_role("developer", "developer", "manual")
        with self.assertRaises(HTTPException):
            admin.lock_user(self.users["admin"].id, self.db, self.users["admin"])

    def test_invalid_role_rejected(self):
        with self.assertRaises(HTTPException):
            self.set_role("developer", "manual", "superuser")

    @patch("routers.admin.send_account_created")
    def test_create_user_with_level_emails_password(self, send):
        user = admin.create_user(
            schemas.UserCreate(email="New@Example.com", name="New", role="auto_twall"),
            self.db, self.users["admin"])
        self.assertEqual((user.email, user.role), ("new@example.com", "auto_twall"))
        send.assert_called_once()
        self.assertEqual(send.call_args.args[0], "new@example.com")

    @patch("routers.admin.send_account_created")
    def test_admin_cannot_create_developer(self, send):
        with self.assertRaises(HTTPException):
            admin.create_user(schemas.UserCreate(email="x@example.com", role="developer"), self.db, self.users["admin"])
        send.assert_not_called()


if __name__ == "__main__":
    unittest.main()
