"""Admin notification emails and developer error reports.

Run from the repository root: python -m unittest discover -s backend/tests -v
"""
import os
from pathlib import Path
import sys
import unittest
from datetime import timedelta
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.pop("DATABASE_URL_PATH", None)
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["SMTP_HOST"] = ""  # never send real email

from clock import utcnow
from database import Base, engine, SessionLocal
import mailer
import models
import schemas
from routers import admin, loans
from services import errors, notifications

TRIP = schemas.TripDetails(location="Dalkey <b>Quarry</b>", partners="Sam", climbing=["trad"])


class NotificationTests(unittest.TestCase):
    def setUp(self):
        Base.metadata.create_all(engine)
        self.db = SessionLocal()
        self.borrower = models.User(email="member@example.com", name="Member", password_hash="x")
        self.auto = models.User(email="auto@example.com", password_hash="x", role="auto")
        self.admin = models.User(email="admin@example.com", password_hash="x", role="admin")
        self.dev = models.User(email="dev@example.com", password_hash="x", role="developer",
                               notify_requests=False, notify_overdue=False)
        self.db.add_all([self.borrower, self.auto, self.admin, self.dev,
                         models.Item(id=1, tag="007", name="Cam", locker="top")])
        self.db.commit()
        errors._last_emailed.clear()

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(engine)

    def request_loan(self, user, loan_type="standard"):
        return loans.create_loan(
            schemas.LoanCreate(lockers=["top"], days=2, loan_type=loan_type, trip=TRIP), self.db, user)

    # --- Loan requests ---

    @patch("services.notifications.send_loan_request")
    def test_request_emails_opted_in_admins_with_trip(self, send):
        self.request_loan(self.borrower)
        self.assertEqual([c.args[0] for c in send.call_args_list], ["admin@example.com"])
        rows = dict(send.call_args.args[2])
        self.assertEqual(rows["Borrower"], "Member <member@example.com>")
        self.assertEqual(rows["Where"], TRIP.location)
        self.assertEqual(rows["Type"], "Outdoor")

    @patch("services.notifications.send_loan_request")
    def test_auto_approved_loan_sends_no_request(self, send):
        self.request_loan(self.auto)
        send.assert_not_called()

    @patch("services.notifications.send_loan_request")
    def test_locked_admin_gets_no_email(self, send):
        self.admin.is_locked = True
        self.db.commit()
        self.request_loan(self.borrower)
        send.assert_not_called()

    def test_email_tables_escape_typed_in_text(self):
        html = mailer.details_table([("Where", TRIP.location)])
        self.assertIn("&lt;b&gt;Quarry&lt;/b&gt;", html)
        self.assertNotIn("<b>Quarry", html)

    # --- Overdue summary ---

    def make_overdue(self):
        loan = self.request_loan(self.auto)
        loan.item_ids = [1]
        loan.due_date = utcnow() - timedelta(days=1)
        self.db.commit()
        return loan

    @patch("services.notifications.send_overdue_summary")
    def test_overdue_summary_goes_to_admins_not_borrowers(self, send):
        self.make_overdue()
        borrowers = notifications.send_overdue_reminders(self.db, None)
        self.assertEqual(borrowers, ["auto@example.com"])
        self.assertEqual([c.args[0] for c in send.call_args_list], ["admin@example.com"])
        loan_rows = dict(send.call_args.args[1][0])
        self.assertEqual(loan_rows["Items"], "#007 Cam")
        self.assertEqual(loan_rows["Overdue by"], "1 day")

    def test_twall_email_shows_one_date_not_a_range(self):
        loan = models.Loan(user_id=self.auto.id, item_ids=[], lockers=["top"], status="pending_review",
                           loan_type="twall", start_date=utcnow(), due_date=utcnow() + timedelta(days=1))
        rows = dict(notifications.loan_rows(loan))
        self.assertIn("Date", rows)
        self.assertNotIn(" to ", rows["Date"])

    @patch("services.notifications.send_overdue_summary")
    def test_nothing_overdue_sends_nothing(self, send):
        self.request_loan(self.auto)
        self.assertEqual(notifications.send_overdue_reminders(self.db, None), [])
        send.assert_not_called()

    def test_admin_changes_own_notifications(self):
        admin.update_notifications(
            schemas.NotificationSettings(notify_requests=False, notify_overdue=True), self.db, self.admin)
        self.assertEqual(notifications.admin_emails(self.db, "notify_requests"), [])
        self.assertEqual(notifications.admin_emails(self.db, "notify_overdue"), ["admin@example.com"])

    # --- Error reports ---

    @patch("services.errors.send_error_report")
    def test_errors_email_developers_at_most_hourly(self, send):
        errors.report_error("KeyError in GET /loans/my", "Traceback ...")
        errors.report_error("KeyError in GET /loans/my", "Traceback ...")
        errors.report_error("ValueError in POST /loans", "Traceback ...")
        self.assertEqual([c.args[:2] for c in send.call_args_list], [
            ("dev@example.com", "KeyError in GET /loans/my"),
            ("dev@example.com", "ValueError in POST /loans"),
        ])


if __name__ == "__main__":
    unittest.main()
