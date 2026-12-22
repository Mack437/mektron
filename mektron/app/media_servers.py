import time, httpx, settings
from db import db, log

async def plex_refresh(kind: str):
    url, tok = settings.get("plex_url"), settings.get("plex_token")
    sec = settings.get("plex_movie_section" if kind == "movie" else "plex_show_section")
    if not (url and tok and sec):
        return
    async with httpx.AsyncClient(timeout=20) as cl:
        await cl.get(f"{url.rstrip('/')}/library/sections/{sec}/refresh", headers={"X-Plex-Token": tok})

async def plex_sessions():
    url, tok = settings.get("plex_url"), settings.get("plex_token")
    if not (url and tok):
        return
    try:
        async with httpx.AsyncClient(timeout=15) as cl:
            r = await cl.get(f"{url.rstrip('/')}/status/sessions",
                             headers={"X-Plex-Token": tok, "Accept": "application/json"})
            data = r.json()
    except Exception:
        return
    for s in (data.get("MediaContainer", {}) or {}).get("Metadata", []) or []:
        pct = (s.get("viewOffset") or 0) / max(1, s.get("duration") or 1) * 100
        if pct < 85:
            continue
        guid = ""
        for g in s.get("Guid", []) or []:
            if "imdb" in g.get("id", ""):
                guid = g["id"].split("//")[-1]
        with db() as c:
            if c.execute("SELECT 1 FROM watch_log WHERE title=? AND at>?",
                         (s.get("title"), int(time.time()) - 6 * 3600)).fetchone():
                continue
            c.execute("INSERT INTO watch_log(imdb_id,title,kind,source,user,percent,at) "
                      "VALUES(?,?,?,?,?,?,?)",
                      (guid, s.get("title"), "movie" if s.get("type") == "movie" else "show",
                       "plex", (s.get("User") or {}).get("title"), pct, int(time.time())))
        log("info", f"watched: {s.get('title')}")

async def abs_scan():
    url, tok, lib = settings.get("abs_url"), settings.get("abs_token"), settings.get("abs_library")
    if not (url and tok and lib):
        return
    async with httpx.AsyncClient(timeout=20) as cl:
        await cl.post(f"{url.rstrip('/')}/api/libraries/{lib}/scan",
                      headers={"Authorization": f"Bearer {tok}"})

async def abs_progress():
    url, tok = settings.get("abs_url"), settings.get("abs_token")
    if not (url and tok):
        return
    try:
        async with httpx.AsyncClient(timeout=20) as cl:
            r = await cl.get(f"{url.rstrip('/')}/api/me/progress",
                             headers={"Authorization": f"Bearer {tok}"})
            rows = r.json()
    except Exception:
        return
    for p in (rows if isinstance(rows, list) else rows.get("libraryItems", [])):
        pct = (p.get("progress") or 0) * 100
        if pct < 85:
            continue
        name = (p.get("mediaMetadata") or {}).get("title") or p.get("title") or "audiobook"
        with db() as c:
            if c.execute("SELECT 1 FROM watch_log WHERE title=? AND at>?",
                         (name, int(time.time()) - 6 * 3600)).fetchone():
                continue
            c.execute("INSERT INTO watch_log(title,kind,source,percent,at) VALUES(?,?,?,?,?)",
                      (name, "audiobook", "audiobookshelf", pct, int(time.time())))
