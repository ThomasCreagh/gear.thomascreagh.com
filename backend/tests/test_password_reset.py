"""Self-service password reset checks using an isolated SQLite database.

Run from the repository root: python -m unittest discover -s backend/tests -v
"""
import os
from pathlib import Path
import sys
import unittest
from datetime import timedelta

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.pop("DATABASE_URL_PATH", None)
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["SMTP_HOST"] = ""  # never send real email

from fastapi import BackgroundTasks, HTTPException
from clock import utcnow
from database import Base, engine, SessionLocal
from auth import hash_password, verify_password
import models
import schemas
from routers import users


class PasswordResetTests(unittest.TestCase):
    def setUp(self):
        Base.metadata.create_all(engine)
        self.db = SessionLocal()
        user = models.User(email="climber@example.com", password_hash=hash_password("oldpassword"))
        self.db.add(user)
        self.db.commit()
        self.user_id = user.id

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(engine)

    def request(self, email="climber@example.com"):
        tasks = BackgroundTasks()
        response = users.forgot_password(schemas.PasswordResetRequest(email=email), tasks, self.db)
        return response, tasks.tasks

    def token_from(self, tasks):
        return tasks[0].args[1].split("token=")[1]

    def reset(self, token):
        """Confirm a reset link; returns the emailed new password."""
        tasks = BackgroundTasks()
        users.reset_password(schemas.PasswordResetConfirm(token=token), tasks, self.db)
        return tasks.tasks[0].args[1]

    def test_unknown_email_gets_same_response_and_no_email(self):
        known, _ = self.request()
        unknown, tasks = self.request("nobody@example.com")
        self.assertEqual(known, unknown)
        self.assertEqual(tasks, [])

    def test_requests_are_rate_limited_per_account(self):
        sent = [self.request()[1] for _ in range(users.RESET_RATE_LIMIT + 2)]
        self.assertEqual(sum(len(t) for t in sent), users.RESET_RATE_LIMIT)

    def test_rate_limit_resets_after_window(self):
        for _ in range(users.RESET_RATE_LIMIT):
            self.request()
        self.db.query(models.PasswordResetToken).update(
            {"created_at": utcnow() - users.RESET_RATE_WINDOW - timedelta(minutes=1)})
        self.db.commit()
        self.assertEqual(len(self.request()[1]), 1)

    def test_requesting_a_link_keeps_the_old_password(self):
        self.request()
        user = self.db.get(models.User, self.user_id)
        self.assertTrue(verify_password("oldpassword", user.password_hash))

    def test_token_emails_random_password_once_and_cancels_others(self):
        first = self.token_from(self.request()[1])
        second = self.token_from(self.request()[1])
        new_password = self.reset(second)
        user = self.db.get(models.User, self.user_id)
        self.assertTrue(verify_password(new_password, user.password_hash))
        self.assertFalse(verify_password("oldpassword", user.password_hash))
        for token in (first, second):
            with self.assertRaises(HTTPException):
                self.reset(token)

    def test_expired_token_rejected(self):
        token = self.token_from(self.request()[1])
        self.db.query(models.PasswordResetToken).update(
            {"expires_at": utcnow() - timedelta(seconds=1)})
        self.db.commit()
        with self.assertRaises(HTTPException):
            self.reset(token)

    def test_raw_token_not_stored(self):
        token = self.token_from(self.request()[1])
        stored = self.db.query(models.PasswordResetToken).one()
        self.assertNotEqual(stored.token_hash, token)


if __name__ == "__main__":
    unittest.main()
