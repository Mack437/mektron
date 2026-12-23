import os, sqlite3, time, contextlib

DB = os.environ.get("MEKTRON_DB", "/data/mektron.db")

SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS titles (
  imdb_id TEXT PRIMARY KEY, kind TEXT NOT NULL, title TEXT NOT NULL, year INTEGER,
  poster TEXT, backdrop TEXT, overview TEXT, genres TEXT DEFAULT '[]', runtime INTEGER,
  rating REAL, released INTEGER DEFAULT 1, release_date TEXT, added_at INTEGER,
  director TEXT, writers TEXT, cast TEXT, awards TEXT, trailer TEXT);
CREATE TABLE IF NOT EXISTS requests (
  id INTEGER PRIMARY KEY AUTOINCREMENT, imdb_id TEXT NOT NULL, status TEXT NOT NULL,
  progress REAL DEFAULT 0, hash TEXT, torrent_name TEXT, size INTEGER, seeders INTEGER,
  score REAL, tries INTEGER DEFAULT 0, last_try INTEGER, error TEXT, note TEXT,
  created_at INTEGER, updated_at INTEGER);
CREATE TABLE IF NOT EXISTS watch_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT, imdb_id TEXT, title TEXT, kind TEXT, source TEXT,
  user TEXT, position REAL, percent REAL, at INTEGER);
CREATE TABLE IF NOT EXISTS activity (
  id INTEGER PRIMARY KEY AUTOINCREMENT, level TEXT, msg TEXT, at INTEGER);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, val TEXT);
"""
MIGRATE = {"titles": [("director", "TEXT"), ("writers", "TEXT"), ("cast", "TEXT"), ("awards", "TEXT"), ("trailer", "TEXT")]}

def connect():
    c = sqlite3.connect(DB, timeout=30)
    c.row_factory = sqlite3.Row
    return c

@contextlib.contextmanager
def db():
    c = connect()
    try:
        yield c
        c.commit()
    finally:
        c.close()

def init():
    os.makedirs(os.path.dirname(DB) or ".", exist_ok=True)
    with db() as c:
        c.executescript(SCHEMA)
        for table, cols in MIGRATE.items():
            have = {r["name"] for r in c.execute(f"PRAGMA table_info({table})")}
            for name, typ in cols:
                if name not in have:
                    c.execute(f"ALTER TABLE {table} ADD COLUMN {name} {typ}")

def log(level, msg):
    with db() as c:
        c.execute("INSERT INTO activity(level,msg,at) VALUES(?,?,?)", (level, msg, int(time.time())))
