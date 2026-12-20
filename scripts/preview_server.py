"""Serve the real frontend with fake API data, for checking the UI without a database.

    python3 scripts/preview_server.py [port]

Standard library only. Every page loads as a developer account; actions that
change data answer with an error, since nothing is stored. The backend tests
cover behaviour; this is for looking at layout.
"""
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
        if path == "/uploads/sample.svg":
            self.send_response(200)
            self.send_header("Content-Type", "image/svg+xml")
            self.end_headers()
            return self.wfile.write(SAMPLE_PHOTO)
        return super().do_GET()

    def do_POST(self):
        if self.path.split("?")[0] == "/auth/login":
            return self.send_json({"access_token": "preview", "token_type": "bearer"})
        return self.send_json({"detail": "Preview only: nothing is saved"}, 400)

    do_PUT = do_DELETE = do_POST


if __name__ == "__main__":
    print(f"Preview on http://127.0.0.1:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
