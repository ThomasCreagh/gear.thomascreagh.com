"""Locker-code visibility, upload validation and item edits.

Run from the repository root: python -m unittest discover -s backend/tests -v
"""
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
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

from PIL import Image
from services.uploads import backfill_thumbnails, thumbnail_path


def image_bytes(fmt, size=(1200, 800)):
    out = io.BytesIO()
    Image.new("RGB", size, "red").save(out, fmt)
    return out.getvalue()


JPEG = image_bytes("JPEG")
PNG = image_bytes("PNG")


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
            schemas.LoanCreate(lockers=["top"], days=1, loan_type=loan_type, trip=schemas.TripDetails(location="Dalkey", partners="Sam", climbing=["trad"])), self.db, user)

    # --- Locker codes ---

    def test_audit_entry_names_the_new_loan(self):
        loan = self.create_loan(self.auto)
        entry = self.db.query(models.AuditLog).filter_by(action="loan_created").one()
        self.assertTrue(entry.details.startswith(f"Loan {loan.id}: "))

    def test_auto_approved_user_gets_codes(self):
        loan = self.create_loan(self.auto)
        self.assertEqual(loan.locker_codes, {"top": "1234"})
        self.assertEqual(loan.door_code, "door")

    def test_manual_user_gets_codes_only_once_approved(self):
        for loan_type in ("standard", "twall"):
            loan = self.create_loan(self.manual, loan_type)
            self.assertEqual(loan.status, "pending_review")
            self.assertIsNone(loan.locker_codes)
            self.assertIsNone(loan.door_code)
            with patch("services.notifications.send_loan_decision") as send:
                loans.approve_loan(loan.id, self.db, self.auto)
            self.db.refresh(loan)
            self.assertEqual(loan.locker_codes, {"top": "1234"})
            self.assertEqual(loan.door_code, "door")
            send.assert_called_once()
            self.assertEqual(send.call_args.args[:2], ("manual@example.com", True))

    def test_denied_request_emails_borrower_without_codes(self):
        loan = self.create_loan(self.manual)
        with patch("services.notifications.send_loan_decision") as send:
            loans.deny_loan(loan.id, self.db, self.auto)
        self.db.refresh(loan)
        self.assertIsNone(loan.locker_codes)
        self.assertEqual(send.call_args.args[:2], ("manual@example.com", False))

    def test_cancelled_request_sends_no_email(self):
        loan = self.create_loan(self.manual)
        with patch("services.notifications.send_loan_decision") as send:
            loans.deny_loan(loan.id, self.db, self.auto, notify=False)
        self.db.refresh(loan)
        self.assertEqual(loan.status, "denied")
        send.assert_not_called()

    # --- Trip details ---

    def create_outdoor(self, **trip):
        return loans.create_loan(
            schemas.LoanCreate(lockers=["top"], days=1, trip=schemas.TripDetails(**trip) if trip else None),
            self.db, self.auto)

    def test_outdoor_loan_needs_where_who_and_climbing(self):
        for trip in ({}, {"location": "Dalkey", "partners": "Sam"},
                     {"location": "Dalkey", "partners": "  ", "climbing": ["trad"]},
                     {"location": "Dalkey", "partners": "Sam", "climbing": []},
                     {"location": "Dalkey", "partners": "Sam", "climbing": ["ice"]}):
            with self.subTest(trip=trip), self.assertRaises(HTTPException):
                self.create_outdoor(**trip)

    def test_outdoor_trip_saved_and_shown_to_admin(self):
        loan = self.create_outdoor(location=" Dalkey ", partners="Sam", climbing=["trad", "sport", "trad"])
        self.assertEqual(loan.trip, {"location": "Dalkey", "partners": "Sam", "climbing": ["trad", "sport"], "notes": None})
        listed = admin.list_loans(False, self.db, self.auto)
        self.assertEqual(listed[0]["trip"]["location"], "Dalkey")

    def test_twall_loan_ignores_trip(self):
        loan = loans.create_loan(
            schemas.LoanCreate(lockers=["top"], days=1, loan_type="twall",
                               trip=schemas.TripDetails(location="x", partners="y", climbing=["trad"])),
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

    def test_file_that_only_starts_like_an_image_rejected(self):
        with self.assertRaises(HTTPException):
            items.upload_item_image(1, upload(b"\x89PNG\r\n\x1a\n<script>alert(1)</script>"), self.db, self.auto)

    def test_upload_keeps_full_image_and_adds_small_preview(self):
        item = items.upload_item_image(1, upload(JPEG), self.db, self.auto)
        full = os.path.join(_uploads.name, item.image_path)
        with open(full, "rb") as saved:
            self.assertEqual(saved.read(), JPEG)
        with Image.open(thumbnail_path(_uploads.name, item.image_path)) as thumb:
            self.assertEqual((thumb.format, max(thumb.size)), ("WEBP", 600))

    def test_replaced_loan_photo_removes_old_preview(self):
        loan = self.create_loan(self.auto)
        first = loans.upload_photo(loan.id, "top", "return", upload(JPEG), self.db, self.auto)
        old_thumb = thumbnail_path(_uploads.name, os.path.basename(first["path"]))
        self.assertTrue(os.path.exists(old_thumb))
        loans.upload_photo(loan.id, "top", "return", upload(PNG), self.db, self.auto)
        self.assertFalse(os.path.exists(first["path"]))
        self.assertFalse(os.path.exists(old_thumb))

    def test_backfill_makes_missing_previews_only(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "old.png").write_bytes(PNG)
            Path(folder, "notes.txt").write_text("not an image")
            self.assertEqual(backfill_thumbnails(folder), 1)
            self.assertTrue(os.path.exists(thumbnail_path(folder, "old.png")))
            self.assertEqual(backfill_thumbnails(folder), 0)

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


    # --- Availability follows active loans ---

    def loan_holding(self, *item_ids):
        loan = models.Loan(user_id=self.auto.id, item_ids=list(item_ids), lockers=["top"],
                           status="active", loan_type="standard")
        self.db.add(loan)
        self.db.get(models.Item, 1).available = False
        self.db.commit()
        return loan

    def available(self):
        self.db.expire_all()
        return self.db.get(models.Item, 1).available

    def test_item_on_two_loans_stays_out_until_both_returned(self):
        first, second = self.loan_holding(1), self.loan_holding(1)
        loans.admin_toggle_return(first.id, self.db, self.auto)
        self.assertFalse(self.available())
        loans.admin_toggle_return(second.id, self.db, self.auto)
        self.assertTrue(self.available())

    def test_reopening_a_loan_keeps_items_out_after_the_other_is_returned(self):
        old = self.loan_holding(1)
        loans.admin_toggle_return(old.id, self.db, self.auto)
        new = self.loan_holding(1)
        loans.admin_toggle_return(old.id, self.db, self.auto)  # mark not returned
        loans.admin_toggle_return(new.id, self.db, self.auto)
        self.assertFalse(self.available())

    def test_removing_item_from_one_loan_keeps_it_out_if_another_holds_it(self):
        mine, _other = self.loan_holding(1), self.loan_holding(1)
        loans.update_loan(mine.id, schemas.LoanUpdate(item_ids=[]), self.db, self.auto)
        self.assertFalse(self.available())

    def test_admin_cannot_mark_held_item_available(self):
        self.loan_holding(1)
        with self.assertRaises(HTTPException):
            items.update_item(1, schemas.ItemUpdate(available=True), self.db, self.auto)
        self.assertFalse(self.available())

    def test_deleting_item_removes_it_from_groups(self):
        self.db.add_all([models.Item(id=2, name="Nut"),
                         models.GearGroup(id=1, name="Rack", item_ids=[1, 2], group_ids=[])])
        self.db.commit()
        items.delete_item(1, self.db, self.auto)
        self.db.expire_all()
        self.assertEqual(self.db.get(models.GearGroup, 1).item_ids, [2])


if __name__ == "__main__":
    unittest.main()
