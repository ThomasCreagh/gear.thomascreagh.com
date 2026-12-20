"""The notes the Notes tab starts with: tips from past gear officers.

Added once, when the notes table is first created (see main.py), so notes
admins later edit or delete are never put back. Each entry is
(title, visible to members?, body); the crag notes are public beta.
"""

from sqlalchemy.orm import Session

import models

STARTING_AUTHORS = "Connor Doyle, Gear Officer 24/25"

STARTING_NOTES = [
    ("About these notes", False, """\
These notes started as tips from Connor Doyle, Gear Officer 24/25, first kept in the old gear spreadsheet. Please keep them for future gear officers, and add your own.

Spreadsheet-only instructions were left out, since this site now handles signing gear out and in."""),

    ("Lockers", False, """\
Change the locker codes every year when term begins, and don't share the new codes except with current committee members. Be present when members are borrowing gear: open the lockers for them, never just give them the code.

Ideally separate the everyday equipment, like belay plates and harnesses, from specialist stuff like trad gear, outdoor ropes and helmets.

Be extra vigilant about access to, and locking of, the locker with trad gear, as it typically holds the most expensive things."""),

    ("Lending gear", False, """\
Make sure a member borrowing gear for a personal day climbing has relevant experience and will take proper safety precautions (helmets, personal tether, etc.).

When the gear is returned, check it for damage and ask if any big falls were taken on any pieces."""),

    ("Cam maintenance and buying", False, """\
There is a PDF guide from DMM on how to take care of cams, saved in the gear folder of the drive.

If buying new cams, ideally get DMM: they are the easiest to get reslung, so they're a better investment for the club (£9 per cam for a service and resling, free return shipping to a UK address; DMM will also remove any Tough Tags).

BD cams are great but very expensive to resling in comparison: 60%+ of the cost of a new cam when shipping from Ireland (a bit better if you have someone with an address in California)."""),

    ("Soft goods: lifespan and disposal", False, """\
Soft goods such as slings, ropes, harnesses and other life-supporting textiles have a maximum shelf life of 10 years; retire anything older immediately. As a rule of thumb: harnesses and quickdraws 5-6 years, slings 6-7 years, cams 8-9 years. If it can be reslung, look into it. If not, cut the soft good so it's clear it's unsafe to use, then dispose of it.

If in doubt about any soft good, stop using it immediately and consider replacing it. Consult the safety officer and/or other experienced people if unsure, but err on the side of caution.

When buying new soft goods, note the date of manufacture written on the tag in the item's Manufactured date field (companies format the date differently, so some googling may be needed). With time and wear, future gear officers may not otherwise know when it needs retiring."""),

    ("Crash pad maintenance", False, """\
Store taco-style crash pads (no fabric hinge, just folded in half or thirds) open, as leaving them folded for long periods rips the foam. This includes organic pads, as they have a bit of foam connecting the two main pieces.

Try to clean crash pads if they get very muddy. If they get very wet, let them dry naturally, open, in a ventilated area. On some pads you can remove the outer cover so they dry better.

Ideally don't leave pads in the Glendalough or Scalp pad stashes over summer: other climbers will use them heavily, and they're a pain to get back to Trinity unless someone has a car."""),

    ("Rope maintenance", False, """\
If ropes get wet at sea cliffs or are very muddy, dusty or smelly, ideally wash them before their next use and let them dry naturally out of direct sunlight.

Ropes can be washed in a bath using rope detergent (or just lukewarm water) and a rope brush; use as directed on the bottle (YouTube if unsure). Try to keep some rope detergent in the club's inventory.

Don't leave tape on ropes for long periods, as it damages them. If you tape a rope because there aren't enough rope protectors, remove the tape as soon as possible afterwards.

Use the hot knife to cut ropes: tape the area you want to cut first, cut through the tape with the hot knife, then remove the tape.

To measure a cut rope, butterfly coil it and count how many arm spans it takes, then multiply by your height. That gives the approximate length."""),

    ("Hex maintenance", False, """\
If the cord looks tatty or is over 5 years old, replace it with new accessory cord; 7mm does the trick for most. Don't forget to log when it was last reslung.

To resling, tie a double fisherman's so it hangs at a comfortable length from a harness. If you can, keep the knot inside the hex (not possible on some of the smaller ones)."""),

    ("Crag: Ailladie", True, """\
Strictly trad ethics, in the Burren. Great crag, but maybe not for the freshers' trip. Keep in mind the sharp limestone on top ropes: lots of rope protectors needed. Hexes are very useful in the karst limestone.

The Dancing Ledges can be reached by a short walk from the side of the road; everything else is an abseil down (trad only), and a 50m+ static is useful for that."""),

    ("Crag: Lower Cove", True, """\
Strictly trad ethics, in the Mournes. Great crag with lots of different levels of climbing. Be mindful of the death block on top of First Corner. Tricams are very useful.

The way to the top is through a gully at First Corner: sketchy enough but easy to do (take off bags and pass them up). Walking around instead is inadvisable, as the path is very loose."""),

    ("Crag: Slievebinnian", True, """\
Strictly trad ethics, in the Mourne Mountains. A long enough hike with plenty of vertical distance. A bit of bouldering and trad, no real top rope potential. There's a chance of cracks eating your rope if leading, so be mindful."""),

    ("Crag: Slievemageogh", True, """\
Strictly trad ethics, in the Mourne Mountains, a short hike from Henry's cottage. A decent crag with only 3-4 possible top rope routes, from S 4a to VS 4c. The main anchor is the massive boulder and the (kinda hollow sounding) crack on top, which takes a #5 DMM Dragon.

Statics and slings have been cut by the granite, so use rope protectors. Lots of bouldering, but much of it is next to a cliff, so spotting isn't ideal."""),

    ("Crag: Glendalough", True, """\
Strictly trad ethics, in Wicklow. Good for bouldering day trips, but I'd advise against top roping: routes start after a 20 minute scramble and are 60+ metres. It's really only trad multipitch or bouldering."""),

    ("Crag: Dalkey Quarry", True, """\
Strictly trad ethics, in Dublin. Bread and butter for club day trips; you shouldn't need bigger than a #6 DMM Dragon for anything. Rope protectors are pretty useful, as are slings for the gorse.

Good places to set up top ropes: the Eliminates, near the Shield, near Paradise Lost, or Winder's Slab."""),

    ("Crag: El Chorro", True, """\
Sport area with many crags in Spain. People usually go (not officially with the club) in the first few weeks of January. Don't bring fewer than 12 quickdraws between two; ideally have 18. Long ropes are very good: 80m is ideal, 70m is decent, 60m is alright, and 50m limits what you can climb."""),

    ("Crag: Inis Mór", True, """\
Sport crag on the Aran Islands. It's an abseil in, so at least a 30m static is necessary, plus an ascender and a GriGri. Rope protectors are essential, as it's all sharp karst limestone. A 60m rope and 12 draws is all you need for most of the crag.

Sea cliff, so check bolts for corrosion, especially the abseil bolts. A clip stick is useful, as most routes are a bit sketchy unprotected."""),

    ("Crag: Trá na mBó", True, """\
Sport crag in Bunmahon, Waterford, bolted over COVID: maybe 10-12 routes as of 2024. A 60m rope and 12 draws is all you need. Walk in, no abseiling needed.

Watch the tide on the routes further from the entrance, as you can get caught out at high tide. Sea cliff, so check bolts for corrosion. Rams horns at most anchors."""),
]


def add_starting_notes(db: Session):
    db.add_all(models.Note(title=title, body=body, authors=STARTING_AUTHORS, is_public=public)
               for title, public, body in STARTING_NOTES)
    db.commit()
