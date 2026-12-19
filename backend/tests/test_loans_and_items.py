"""Locker-code visibility, upload validation and item edits.

Run from the repository root: python -m unittest discover -s backend/tests -v
"""
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from datetime import datetime, timedelta

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.pop("DATABASE_URL_PATH", None)
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["SMTP_HOST"] = ""  # never send real email
os.environ.pop("UPLOAD_DIR_PATH", None)
_uploads = tempfile.TemporaryDirectory()
os.environ["UPLOAD_DIR"] = _uploads.name

from fastapi import HTTPException, UploadFile
from database import Base, engine, SessionLocal
import models
import schemas
from routers import admin, loans, items

JPEG = b"\xff\xd8\xff\xe0rest-of-jpeg"
PNG = b"\x89PNG\r\n\x1a\nrest-of-png"


def upload(data, filename="photo.jpg"):
    return UploadFile(filename=filename, file=io.BytesIO(data))


class LoansAndItemsTests(unittest.TestCase):
    def setUp(self):
        Base.metadata.create_all(engine)
        self.db = SessionLocal()
        self.auto = models.User(email="auto@example.com", password_hash="x", role="auto")
        self.manual = models.User(email="manual@example.com", password_hash="x")
        self.db.add_all([
            self.auto, self.manual,
            models.LockerCode(locker="top", code="1234"),
            models.LockerCode(locker="twall_door", code="door"),
            models.Item(id=1, name="Cam", description="BD C4", locker="top"),
        ])
        self.db.commit()

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(engine)

    def create_loan(self, user, loan_type="standard"):
        return loans.create_loan(
            schemas.LoanCreate(lockers=["top"], days=1, loan_type=loan_type, trip=schemas.TripDetails(location="Dalkey", partners="Sam", climbing="trad")), self.db, user)

    # --- Locker codes ---

    def test_auto_approved_user_gets_codes(self):
        loan = self.create_loan(self.auto)
        self.assertEqual(loan.locker_codes, {"top": "1234"})
        self.assertEqual(loan.door_code, "door")

    def test_manual_user_gets_no_codes_even_after_approval(self):
        for loan_type in ("standard", "twall"):
            loan = self.create_loan(self.manual, loan_type)
            self.assertEqual(loan.status, "pending_review")
            self.assertIsNone(loan.locker_codes)
            self.assertIsNone(loan.door_code)
            loans.approve_loan(loan.id, self.db, self.auto)
            self.db.refresh(loan)
            self.assertIsNone(loan.locker_codes)
            self.assertIsNone(loan.door_code)

    # --- Trip details ---

    def create_outdoor(self, **trip):
        return loans.create_loan(
            schemas.LoanCreate(lockers=["top"], days=1, trip=schemas.TripDetails(**trip) if trip else None),
            self.db, self.auto)

    def test_outdoor_loan_needs_where_who_and_climbing(self):
        for trip in ({}, {"location": "Dalkey", "partners": "Sam"},
                     {"location": "Dalkey", "partners": "  ", "climbing": "trad"}):
            with self.subTest(trip=trip), self.assertRaises(HTTPException):
                self.create_outdoor(**trip)

    def test_outdoor_trip_saved_and_shown_to_admin(self):
        loan = self.create_outdoor(location=" Dalkey ", partners="Sam", climbing="trad")
        self.assertEqual(loan.trip, {"location": "Dalkey", "partners": "Sam", "climbing": "trad", "notes": None})
        listed = admin.list_loans(False, self.db, self.auto)
        self.assertEqual(listed[0]["trip"]["location"], "Dalkey")

    def test_twall_loan_ignores_trip(self):
        loan = loans.create_loan(
            schemas.LoanCreate(lockers=["top"], days=1, loan_type="twall",
                               trip=schemas.TripDetails(location="x", partners="y", climbing="z")),
            self.db, self.auto)
        self.assertIsNone(loan.trip)

    # --- Uploads ---

    def test_photo_extension_comes_from_contents_not_filename(self):
        loan = self.create_loan(self.auto)
        result = loans.upload_photo(loan.id, "top", "return", upload(PNG, "photo.jpg"), self.db, self.auto)
        self.assertTrue(result["path"].endswith(".png"))

    def test_non_image_photo_rejected_and_old_photo_kept(self):
        loan = self.create_loan(self.auto)
        first = loans.upload_photo(loan.id, "top", "return", upload(JPEG), self.db, self.auto)
        with self.assertRaises(HTTPException) as caught:
            loans.upload_photo(loan.id, "top", "return", upload(b"<script>alert(1)</script>", "x.html"), self.db, self.auto)
        self.assertEqual(caught.exception.status_code, 400)
        self.db.expire_all()
        photos = self.db.query(models.LoanPhoto).filter_by(loan_id=loan.id).all()
        self.assertEqual([p.file_path for p in photos], [first["path"]])
        self.assertTrue(os.path.exists(first["path"]))

    def test_item_image_rejects_disguised_file(self):
        with self.assertRaises(HTTPException):
            items.upload_item_image(1, upload(b"<svg onload=alert(1)>", "gear.png"), self.db, self.auto)

    # --- Item edits ---

    def test_item_field_can_be_cleared(self):
        items.update_item(1, schemas.ItemUpdate(description=None), self.db, self.auto)
        self.db.refresh(self.db.get(models.Item, 1))
        self.assertIsNone(self.db.get(models.Item, 1).description)

    def test_unsent_fields_are_left_alone(self):
        items.update_item(1, schemas.ItemUpdate(name="Big Cam"), self.db, self.auto)
        item = self.db.get(models.Item, 1)
        self.assertEqual((item.name, item.description), ("Big Cam", "BD C4"))

    def test_item_name_cannot_be_blanked(self):
        for name in (None, "  "):
            with self.assertRaises(HTTPException):
                items.update_item(1, schemas.ItemUpdate(name=name), self.db, self.auto)

    def test_item_values_must_be_known(self):
        for update in ({"category": "spaceship"}, {"locker": "basement"}, {"status": "lost"}):
            with self.subTest(update=update), self.assertRaises(HTTPException):
                items.update_item(1, schemas.ItemUpdate(**update), self.db, self.auto)
        with self.assertRaises(HTTPException):
            items.create_item(schemas.ItemCreate(name="Rope", category="spaceship"), self.db, self.auto)

    def test_borrower_cannot_change_due_date(self):
        self.assertNotIn("due_date", schemas.LoanUpdate.model_fields)

    def test_restore_makes_item_available(self):
        items.update_item(1, schemas.ItemUpdate(status="retired", available=False), self.db, self.auto)
        items.update_item(1, schemas.ItemUpdate(status="active", available=True), self.db, self.auto)
        item = self.db.get(models.Item, 1)
        self.assertEqual((item.status, item.available), ("active", True))


if __name__ == "__main__":
    unittest.main()
