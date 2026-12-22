import json, os
from db import db

def _env_options():
    p = os.environ.get("MEKTRON_OPTIONS", "/data/options.json")
    if os.path.exists(p):
        with open(p) as f:
            return json.load(f)
    return {}

OPTIONS = _env_options()
DEFAULTS = {"sliders": {"movies": 70, "shows": 60, "anime": 40, "audiobooks": 30}}

def get(key, default=None):
    if key in OPTIONS:
        return OPTIONS[key]
    with db() as c:
        row = c.execute("SELECT val FROM settings WHERE key=?", (key,)).fetchone()
    if row:
        return json.loads(row["val"])
    return DEFAULTS.get(key, default)

def set(key, value):
    with db() as c:
        c.execute("INSERT INTO settings(key,val) VALUES(?,?) "
                  "ON CONFLICT(key) DO UPDATE SET val=excluded.val", (key, json.dumps(value)))
