// Shared display labels. Keep these aligned with backend/constants.py.

// Shown in the nav. Bump on every significant release, together with VERSION
// in backend/constants.py and the ?v= on script and stylesheet links.
const VERSION = "3.1.5";
const LOCKER_LABELS = {
  outdoor: "Outdoor Locker",
  top: "Top Locker",
  bottom: "Bottom Locker",
  pad: "Pad Stash",
};

const CATEGORY_LABELS = {
  harness: "Harness", pad: "Pad", rope: "Rope", cam: "Cam",
  quickdraw: "Quickdraw", nut: "Nut", carabiner: "Carabiner",
  helmet: "Helmet", belay_device: "Belay Device", sling: "Sling",
  rope_protector: "Rope Protector", misc_trad: "Misc Trad", misc: "Misc",
};

const CLIMBING_LABELS = {
  trad: "Trad",
  sport: "Sport",
  outdoor_top_rope: "Outdoor top rope",
  indoor: "Indoor climbing",
  bouldering: "Bouldering",
};
// Names no longer offered on the form, kept so older loans still read well.
const OLD_CLIMBING_LABELS = { indoor_top_rope: "Indoor climbing" };

const ROLE_LABELS = {
  manual: "Manual approval",
  auto_twall: "Auto T-wall",
  auto: "Auto all",
  admin: "Admin",
  developer: "Developer",
};
