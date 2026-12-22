import shutil, time
import settings, tpb, downloader, media_servers
from db import db, log

def space_ok(path, need):
    try:
        return shutil.disk_usage(path).free > need * 2
    except Exception:
        return True

async def sweep():
    if not settings.get("auto_grab", True) or not tpb.base_urls():
        return
    min_s, max_g = settings.get("min_seeders", 3), settings.get("max_size_gb", 25)
    with db() as c:
        rows = c.execute(
            "SELECT r.*, t.title, t.year, t.kind, t.released FROM requests r "
            "JOIN titles t ON t.imdb_id=r.imdb_id "
            "WHERE r.status IN ('hold','unreleased','searching') "
            "AND (r.last_try IS NULL OR r.last_try < ?) LIMIT 20",
            (int(time.time()) - 1800,)).fetchall()

    for r in rows:
        with db() as c:
            c.execute("UPDATE requests SET last_try=?, tries=tries+1, status='searching' WHERE id=?",
                      (int(time.time()), r["id"]))
        hit = await tpb.best(r["title"], r["year"], r["imdb_id"], r["kind"], min_s, max_g)
        if not hit:
            nxt = "hold" if (r["released"] or r["status"] == "hold") else "unreleased"
            with db() as c:
                c.execute("UPDATE requests SET status=? WHERE id=?", (nxt, r["id"]))
            continue
        if not space_ok(downloader.target_path(r["kind"]), hit["size"]):
            log("warn", "low disk space, delaying grabs")
            continue
        try:
            await downloader.push(hit, r["kind"])
        except Exception as e:
            with db() as c:
                c.execute("UPDATE requests SET status='failed', error=? WHERE id=?", (str(e), r["id"]))
            continue
        with db() as c:
            c.execute("UPDATE requests SET status='downloading', hash=?, torrent_name=?, size=?, "
                      "seeders=?, score=?, updated_at=? WHERE id=?",
                      (hit["hash"], hit["name"], hit["size"], hit["seeders"], hit["score"],
                       int(time.time()), r["id"]))

    with db() as c:
        active = c.execute("SELECT * FROM requests WHERE status='downloading'").fetchall()
    q = downloader.Qbt()
    for r in active:
        try:
            info = await q.info(r["hash"])
        except Exception:
            continue
        if not info:
            with db() as c:
                c.execute("UPDATE requests SET status='failed', error='torrent vanished' WHERE id=?", (r["id"],))
            continue
        if info.get("state") in ("error", "missingFiles"):
            with db() as c:
                c.execute("UPDATE requests SET status='failed', error=? WHERE id=?", (info["state"], r["id"]))
            continue
        if info.get("progress", 0) >= 1:
            with db() as c:
                c.execute("UPDATE requests SET status='completed', progress=100, updated_at=? WHERE id=?",
                          (int(time.time()), r["id"]))
                row = c.execute("SELECT kind FROM titles WHERE imdb_id=?", (r["imdb_id"],)).fetchone()
            await media_servers.plex_refresh(row["kind"] if row else "movie")
            await media_servers.abs_scan()
            log("info", f"completed {r['torrent_name']}")
        else:
            with db() as c:
                c.execute("UPDATE requests SET progress=?, updated_at=? WHERE id=?",
                          (round(info.get("progress", 0) * 100, 1), int(time.time()), r["id"]))

async def housekeeping():
    await media_servers.plex_sessions()
    await media_servers.abs_progress()
    with db() as c:
        c.execute("DELETE FROM activity WHERE at < ?", (int(time.time()) - 30 * 86400,))
