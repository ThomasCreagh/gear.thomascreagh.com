"""Shared domain values used by the API and database models."""

# Bump on every significant release; also update VERSION in frontend/static/constants.js.
VERSION = "3.1.5"

LOCKERS = ["outdoor", "top", "bottom", "pad"]
LOCKER_LABELS = {
    "outdoor": "Outdoor Locker",
    "top": "Top Locker",
    "bottom": "Bottom Locker",
    "pad": "Pad Stash",
}

ITEM_STATUSES = ["active", "retired", "missing"]

# Ticked on the outdoor loan form ("What climbing are you doing?").
CLIMBING_TYPES = ["trad", "sport", "outdoor_top_rope", "indoor", "bouldering"]
CLIMBING_LABELS = {
    "trad": "Trad",
    "sport": "Sport",
    "outdoor_top_rope": "Outdoor top rope",
    "indoor": "Indoor climbing",  # lead and top rope at a wall
    "bouldering": "Bouldering",
    "indoor_top_rope": "Indoor climbing",  # v3.1 name; label only, not in CLIMBING_TYPES
}

# Account levels, lowest to highest. Admins and developers also get every
# loan approved automatically; developers additionally see the audit log.
ROLES = ["manual", "auto_twall", "auto", "admin", "developer"]
ROLE_LABELS = {
    "manual": "Manual approval",
    "auto_twall": "Auto T-wall",
    "auto": "Auto all",
    "admin": "Admin",
    "developer": "Developer",
}

CATEGORIES = [
    "harness", "pad", "rope", "cam", "quickdraw", "nut", "carabiner",
    "helmet", "belay_device", "sling", "rope_protector", "misc_trad", "misc",
]

CATEGORY_LABELS = {
    "harness": "Harness", "pad": "Pad", "rope": "Rope", "cam": "Cam",
    "quickdraw": "Quickdraw", "nut": "Nut", "carabiner": "Carabiner",
    "helmet": "Helmet", "belay_device": "Belay Device", "sling": "Sling",
    "rope_protector": "Rope Protector", "misc_trad": "Misc Trad", "misc": "Misc",
}
