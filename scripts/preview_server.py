"""Serve the real frontend with fake API data, for checking the UI without a database.

    python3 scripts/preview_server.py [port]

Standard library only. Every page loads as a developer account. Notes can be
added, edited and deleted (kept in memory until the server stops); other
actions that change data answer with an error. The backend tests cover
behaviour; this is for looking at layout.
"""
import ast
import json
import sys
from datetime import datetime, timedelta
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

FRONTEND = Path(__file__).resolve().parents[1] / "frontend"
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
now = datetime.utcnow()


def iso(moment):
    return moment.strftime("%Y-%m-%dT%H:%M:%S")


ME = {"id": 1, "email": "gear@thomascreagh.com", "name": "Tom", "role": "developer", "is_admin": True,
      "is_locked": False, "notify_requests": True, "notify_overdue": True, "created_at": iso(now)}

# Mix of statuses, long descriptions and missing fields, like the real catalogue.
ITEMS = []
for i, (name, description, locker, category, available, status, made) in enumerate([
    ("harness", "Laco start (small)", "bottom", "harness", False, "retired", None),
    ("harness", "Laco start (small)", "top", "harness", False, "active", None),
    ("harness", None, "top", "harness", False, "retired", "None"),
    ("harness", "Laco start (small)", "top", "harness", True, "active", None),
    ("crashpad", "organic pad", "pad", "pad", True, "active", "2021"),
    ("Seat Harness", "Petzl Voltige", "outdoor", "harness", True, "active", "2019"),
    ("Chest Harness", "Singing Rock", "outdoor", "harness", False, "missing", "2015"),
    ("harness", "LACD - Harness Start 2.0 small", "bottom", "harness", True, "active", "2023"),
    ("Cam", "BD C4 size 0.75 green", "top", "cam", True, "active", "2018"),
    ("Cam", "BD C4 size 1 red", "top", "cam", False, "active", "2018"),
    ("Rope", "60m Mammut 9.5 dry, rope protector included", "bottom", "rope_protector", True, "active", "2020"),
    ("Belay device", "Petzl GriGri", "outdoor", "belay_device", True, "active", "2022"),
], start=1):
    ITEMS.append({"id": i, "name": name, "description": description,
                  "image_path": "sample.svg" if i in (2, 6) else None, "tag": f"{i:03d}",
                  "locker": locker, "category": category, "available": available, "status": status,
                  "manufactured_date": made, "condition_notes": None, "borrowed_by_email": None})

GROUPS = [
    {"id": 1, "name": "12 Quick Draws 1", "image_path": None, "item_ids": [9, 10], "group_ids": []},
    {"id": 2, "name": "Cam assortment 3", "image_path": None, "item_ids": [9, 10, 2], "group_ids": []},
    {"id": 3, "name": "Full trad rack for multi-pitch days", "image_path": None, "item_ids": [2, 4], "group_ids": [2]},
]
TRIP = {"location": "Dalkey Quarry", "partners": "Sam and Alex", "climbing": ["trad", "outdoor_top_rope"],
        "notes": "Back by 6pm"}
LOANS = [
    {"id": 3, "user_id": 1, "item_ids": [10], "lockers": ["top"], "locker_codes": {"top": "4821"}, "door_code": "1357",
     "due_date": iso((now + timedelta(days=3)).replace(hour=0, minute=0, second=0)), "start_date": iso(now),
     "status": "active", "loan_type": "standard", "trip": TRIP, "created_at": iso(now), "returned_at": None, "photos": []},
    {"id": 2, "user_id": 1, "item_ids": [], "lockers": ["outdoor"], "locker_codes": None, "door_code": None,
     "due_date": iso(now + timedelta(days=5)), "start_date": iso(now), "status": "pending_review", "loan_type": "standard",
     "trip": TRIP, "created_at": iso(now), "returned_at": None, "photos": []},
    {"id": 1, "user_id": 1, "item_ids": [6], "lockers": ["outdoor"], "locker_codes": None, "door_code": None,
     "due_date": iso(now - timedelta(days=9)), "start_date": iso(now - timedelta(days=12)), "status": "returned",
     "loan_type": "standard", "trip": None, "created_at": iso(now - timedelta(days=12)),
     "returned_at": iso(now - timedelta(days=9)), "photos": []},
]
USERS = [
    ME,
    {**ME, "id": 2, "email": "hearnesl@tcd.ie", "name": "Leo", "role": "manual", "is_admin": False},
    {**ME, "id": 3, "email": "brownse@tcd.ie", "name": "Sean Brown", "role": "auto_twall", "is_admin": False},
    {**ME, "id": 4, "email": "rfortune@tcd.ie", "name": None, "role": "auto", "is_admin": False, "is_locked": True},
    {**ME, "id": 5, "email": "admin@tcd.ie", "name": "Second Admin", "role": "admin", "is_admin": True},
]
ADMIN_LOANS = [{**loan, "user_email": "hearnesl@tcd.ie",
                "item_names": [ITEMS[i - 1]["name"] for i in loan["item_ids"]]} for loan in LOANS]
ADMIN_LOANS[0]["due_date"] = iso(now - timedelta(days=1))  # one overdue
CODES = {locker: {"code": code, "updated_at": iso(now)}
         for locker, code in {"outdoor": "1111", "top": "4821", "bottom": "9090", "twall_door": "1357"}.items()}
AUDIT = [{"id": 1, "user_id": 1, "action": "loan_created",
          "details": "type=outside, lockers=['top'], status=active", "timestamp": iso(now)}]

# Stand-in photo for items 2 and 6. There is no thumbs/ copy, so pages also
# exercise the fallback to the full image used for photos from before v3.1.
SAMPLE_PHOTO = b"""<svg xmlns="http://www.w3.org/2000/svg" width="400" height="300">
<rect width="400" height="300" fill="#94a3b8"/><circle cx="200" cy="150" r="80" fill="#e11d48"/></svg>"""

# The real starting notes, read from the backend source without importing it
# (that would need SQLAlchemy).
_notes_source = (Path(__file__).resolve().parents[1] / "backend" / "services" / "notes.py").read_text()
_constants = {node.targets[0].id: ast.literal_eval(node.value) for node in ast.parse(_notes_source).body
              if isinstance(node, ast.Assign) and node.targets[0].id in ("STARTING_NOTES", "STARTING_AUTHORS")}
NOTES = [{"id": i, "title": title, "body": body, "authors": _constants["STARTING_AUTHORS"], "is_public": public,
          "updated_at": iso(now), "updated_by_name": None}
         for i, (title, public, body) in enumerate(_constants["STARTING_NOTES"], start=1)]

ROUTES = {
    "/health": {"status": "ok", "version": "preview"},
    "/auth/me": ME,
    "/items": [item for item in ITEMS if item["status"] == "active"],
    "/items/all": ITEMS,
    "/items/groups": GROUPS,
    "/items/groups/all": GROUPS,
    "/loans/my": LOANS,
    "/admin/users": USERS,
    "/admin/loans": ADMIN_LOANS,
    "/admin/locker-code": CODES,
    "/admin/audit-log": AUDIT,
}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(FRONTEND), **kwargs)

    def send_json(self, data, status=200):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ROUTES:
            return self.send_json(ROUTES[path])
        if path == "/admin/notes":
            return self.send_json(sorted(NOTES, key=lambda note: note["title"]))
        if path == "/notes":
            return self.send_json(sorted((n for n in NOTES if n["is_public"]), key=lambda note: note["title"]))
        if path == "/uploads/sample.svg":
            self.send_response(200)
            self.send_header("Content-Type", "image/svg+xml")
            self.end_headers()
            return self.wfile.write(SAMPLE_PHOTO)
        return super().do_GET()

    def read_json(self):
        return json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")

    def save_note(self, note_id=None):
        data = self.read_json()
        if not data.get("title", "").strip():
            return self.send_json({"detail": "A note needs a title"}, 400)
        note = next((n for n in NOTES if n["id"] == note_id), None)
        if note is None:
            note = {"id": max((n["id"] for n in NOTES), default=0) + 1}
            NOTES.append(note)
        note.update(title=data["title"].strip(), body=data.get("body", "").strip(),
                    authors=data.get("authors", "").strip() or None, is_public=bool(data.get("is_public")),
                    updated_at=iso(datetime.utcnow()), updated_by_name=ME["name"])
        return self.send_json(note)

    def do_POST(self):
        path = self.path.split("?")[0]
        if path == "/auth/login":
            return self.send_json({"access_token": "preview", "token_type": "bearer"})
        if path == "/admin/notes":
            return self.save_note()
        return self.send_json({"detail": "Preview only: nothing is saved"}, 400)

    def do_PUT(self):
        path = self.path.split("?")[0]
        if path.startswith("/admin/notes/"):
            return self.save_note(int(path.rsplit("/", 1)[1]))
        return self.send_json({"detail": "Preview only: nothing is saved"}, 400)

    def do_DELETE(self):
        path = self.path.split("?")[0]
        if path.startswith("/admin/notes/"):
            note_id = int(path.rsplit("/", 1)[1])
            NOTES[:] = [n for n in NOTES if n["id"] != note_id]
            return self.send_json({"message": "Note deleted"})
        return self.send_json({"detail": "Preview only: nothing is saved"}, 400)


if __name__ == "__main__":
    print(f"Preview on http://127.0.0.1:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
