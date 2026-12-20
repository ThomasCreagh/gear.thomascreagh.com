"""Admin notes: create, edit, delete, who may use them, and the starting tips.

Run from the repository root: python -m unittest discover -s backend/tests -v
"""
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.pop("DATABASE_URL_PATH", None)
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["SMTP_HOST"] = ""  # never send real email

from fastapi import HTTPException
from database import Base, engine, SessionLocal
from auth import get_admin_user
import models
import schemas
from routers import admin
from services.notes import STARTING_NOTES, add_starting_notes


class NoteTests(unittest.TestCase):
    def setUp(self):
        Base.metadata.create_all(engine)
        self.db = SessionLocal()
        self.admin = models.User(email="admin@example.com", name="Tom", password_hash="x", role="admin")
        self.db.add(self.admin)
        self.db.commit()

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(engine)

    def actions(self):
        return [entry.action for entry in self.db.query(models.AuditLog).order_by(models.AuditLog.id)]

    def test_create_edit_delete_and_audit(self):
        note = admin.create_note(schemas.NoteIn(title="  Lockers ", body="Change codes each term\n"), self.db, self.admin)
        self.assertEqual((note.title, note.body, note.updated_by_name), ("Lockers", "Change codes each term", "Tom"))

        admin.update_note(note.id, schemas.NoteIn(title="Lockers", body="Change codes every September"), self.db, self.admin)
        self.assertEqual(admin.list_notes(self.db, self.admin)[0].body, "Change codes every September")

        admin.delete_note(note.id, self.db, self.admin)
        self.assertEqual(admin.list_notes(self.db, self.admin), [])
        self.assertEqual(self.actions(), ["note_created", "note_updated", "note_deleted"])

    def test_note_needs_a_title(self):
        with self.assertRaises(HTTPException):
            admin.create_note(schemas.NoteIn(title="  ", body="text"), self.db, self.admin)

    def test_missing_note_is_404(self):
        with self.assertRaises(HTTPException) as caught:
            admin.update_note(99, schemas.NoteIn(title="x"), self.db, self.admin)
        self.assertEqual(caught.exception.status_code, 404)

    def test_every_notes_route_is_admin_only(self):
        routes = [route for route in admin.router.routes if "/notes" in route.path]
        self.assertEqual(len(routes), 4)
        for route in routes:
            with self.subTest(route=f"{route.methods} {route.path}"):
                self.assertIn(get_admin_user, [dep.call for dep in route.dependant.dependencies])

    def test_starting_notes_listed_by_title(self):
        add_starting_notes(self.db)
        titles = [note.title for note in admin.list_notes(self.db, self.admin)]
        self.assertEqual(len(titles), len(STARTING_NOTES))
        self.assertEqual(titles, sorted(titles))
        self.assertEqual(titles[0], "About these notes")


if __name__ == "__main__":
    unittest.main()
