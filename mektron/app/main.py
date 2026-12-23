import asyncio, json, os, time, urllib.parse
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from pydantic import BaseModel

import db, settings, auth, imdb, tpb, downloader, jobs, media_servers

sched = AsyncIOScheduler()
OPEN_API = {"/api/auth", "/api/auth/setup", "/api/auth/unlock", "/api/ping"}
OPEN_FILES = {"/login.html", "/favicon.ico"}
FAILS: dict[str, list[float]] = {}

def throttled(ip: str) -> bool:
    now = time.time()
    recent = [t for t in FAILS.get(ip, []) if now - t < 300]
    FAILS[ip] = recent
    return len(recent) >= 5

def note_fail(ip: str):
    FAILS.setdefault(ip, []).append(time.time())

def mask_err(text: str | None, url: str | None, reveal: bool = False) -> str | None:
    if not text or reveal or not url:
        return text
    parsed = urllib.parse.urlparse(url)
    host = parsed.netloc
    return text.replace(url, "[hidden]").replace(host, "[hidden]") if host else text.replace(url, "[hidden]")

@asynccontextmanager
async def lifespan(app):
    db.init()
    pw = settings.get("panel_password")
    if pw:
        auth.set_pw(pw)
    sched.add_job(jobs.sweep, "interval", minutes=5, max_instances=1)
    sched.add_job(jobs.housekeeping, "interval", minutes=2, max_instances=1)
    sched.start()
    try:
        await downloader.Qbt().apply_proxy()
    except Exception as e:
        db.log("warn", f"qBittorrent unreachable at boot: {e}")
    yield
    sched.shutdown(wait=False)

app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None)

@app.middleware("http")
async def guard(request: Request, call_next):
    prefix = request.headers.get("x-ingress-path", "").rstrip("/")
    if prefix and request.scope["path"].startswith(prefix):
        request.scope["root_path"] = prefix
        request.scope["path"] = request.scope["path"][len(prefix):] or "/"
    path = request.scope["path"]
    if path == "/api/webhooks/plex":
        want = settings.get("webhook_key") or ""
        if want and request.query_params.get("key") != want:
            return JSONResponse({"detail": "invalid webhook key"}, status_code=403)
        return await call_next(request)
    if path in OPEN_API or path in OPEN_FILES:
        return await call_next(request)
    authed = auth.valid(request.cookies.get(auth.COOKIE))
    if path.startswith("/api/"):
        if not authed:
            return JSONResponse({"detail": "locked", "configured": auth.configured()}, status_code=401)
    elif path in ("/", "/index.html") and not authed:
        return RedirectResponse(url=(prefix + "/login.html") if prefix else "login.html", status_code=302)
    resp = await call_next(request)
    if authed:
        resp.headers["Cache-Control"] = "no-store"
    return resp

class Req(BaseModel):
    imdb_id: str | None = None
    kind: str = "movie"
    hold: bool = False

class Pw(BaseModel):
    password: str

@app.get("/api/ping")
async def ping():
    return {"ok": True}

@app.get("/api/auth")
async def auth_state(request: Request):
    return {"configured": auth.configured(),
            "unlocked": auth.valid(request.cookies.get(auth.COOKIE)),
            "tpb_configured": bool(tpb.base_urls())}

@app.post("/api/auth/setup")
async def auth_setup(body: Pw):
    if auth.configured():
        raise HTTPException(409, "already set")
    if len(body.password) < 4:
        raise HTTPException(400, "minimum 4 characters")
    auth.set_pw(body.password)
    r = Response(json.dumps({"ok": True}), media_type="application/json")
    r.set_cookie(auth.COOKIE, auth.issue(), max_age=auth.MAX_AGE,
                 httponly=True, samesite="lax", path="/")
    return r

@app.post("/api/auth/unlock")
async def auth_unlock(body: Pw, request: Request):
    ip = request.client.host if request.client else "unknown"
    if throttled(ip):
        raise HTTPException(429, "too many attempts — try again in 5 minutes")
    if not auth.verify(body.password):
        note_fail(ip)
        raise HTTPException(401, "wrong password")
    FAILS.pop(ip, None)
    r = Response(json.dumps({"ok": True}), media_type="application/json")
    r.set_cookie(auth.COOKIE, auth.issue(), max_age=auth.MAX_AGE,
                 httponly=True, samesite="lax", path="/")
    return r

@app.post("/api/auth/lock")
async def auth_lock():
    r = Response(json.dumps({"ok": True}), media_type="application/json")
    r.delete_cookie(auth.COOKIE, path="/")
    return r

@app.get("/api/tpb/test")
async def tpb_test(url: str):
    return await tpb.probe(url)

@app.get("/api/health")
async def health():
    return {"ok": True, "vpn": settings.get("vpn_mode"), "tpb": bool(tpb.base_urls())}

@app.get("/api/search")
async def search(q: str):
    if not q.strip():
        return []
    mid = imdb.parse_imdb(q)
    if mid:
        return [await imdb.meta(mid, "movie")]
    return await imdb.search(q)

@app.get("/api/meta/{imdb_id}")
async def meta(imdb_id: str, kind: str = "movie"):
    try:
        return await imdb.meta(imdb_id, kind)
    except Exception as e:
        raise HTTPException(502, str(e))

@app.get("/api/releases/{imdb_id}")
async def releases(imdb_id: str, kind: str = "movie", title: str = "", year: int | None = None):
    try:
        return await tpb.search(title or imdb_id, year, imdb_id, kind,
                                settings.get("min_seeders", 3), settings.get("max_size_gb", 25))
    except tpb.NotConfigured as e:
        raise HTTPException(409, str(e))

@app.post("/api/request")
async def request_media(body: Req):
    if not body.imdb_id:
        raise HTTPException(400, "imdb_id required")
    m = await imdb.meta(body.imdb_id, body.kind)
    now = int(time.time())
    with db.db() as c:
        c.execute("""INSERT INTO titles(imdb_id,kind,title,year,poster,backdrop,overview,
                     genres,runtime,rating,released,release_date,added_at,
                     director,writers,cast,awards,trailer)
                     VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                     ON CONFLICT(imdb_id) DO UPDATE SET title=excluded.title,
                       released=excluded.released, release_date=excluded.release_date,
                       director=excluded.director, writers=excluded.writers,
                       cast=excluded.cast, awards=excluded.awards, trailer=excluded.trailer""",
                  (m["imdb_id"], m["kind"], m["title"], m["year"], m["poster"], m["backdrop"],
                   m["overview"], json.dumps(m["genres"]), m["runtime"], m["rating"],
                   1 if m["released"] else 0, m["release_date"], now,
                   m.get("director"), m.get("writers"), m.get("cast"),
                   m.get("awards"), m.get("trailer")))
        dup = c.execute("SELECT id FROM requests WHERE imdb_id=? AND status NOT IN "
                        "('cancelled','failed')", (m["imdb_id"],)).fetchone()
        if dup:
            return {"id": dup["id"], "status": "exists"}
        status = "hold" if body.hold else ("unreleased" if not m["released"] else "searching")
        rid = c.execute("INSERT INTO requests(imdb_id,status,created_at,updated_at) VALUES(?,?,?,?)",
                        (m["imdb_id"], status, now, now)).lastrowid
    if status != "unreleased":
        asyncio.create_task(jobs.sweep())
    return {"id": rid, "status": status}

@app.get("/api/requests")
async def list_requests():
    with db.db() as c:
        rows = c.execute("""SELECT r.*, t.title, t.year, t.poster, t.kind, t.genres
                            FROM requests r JOIN titles t ON t.imdb_id=r.imdb_id
                            ORDER BY r.updated_at DESC LIMIT 300""").fetchall()
    return [dict(r) for r in rows]

@app.post("/api/requests/{rid}/hold")
async def hold(rid: int):
    with db.db() as c:
        c.execute("UPDATE requests SET status='hold', updated_at=? WHERE id=?", (int(time.time()), rid))
    return {"ok": True}

@app.post("/api/requests/{rid}/cancel")
async def cancel(rid: int):
    with db.db() as c:
        row = c.execute("SELECT hash FROM requests WHERE id=?", (rid,)).fetchone()
        c.execute("UPDATE requests SET status='cancelled' WHERE id=?", (rid,))
    if row and row["hash"]:
        try:
            await downloader.Qbt().delete(row["hash"])
        except Exception:
            pass
    return {"ok": True}

@app.post("/api/requests/{rid}/retry")
async def retry(rid: int):
    with db.db() as c:
        c.execute("UPDATE requests SET status='searching', last_try=NULL, error=NULL WHERE id=?", (rid,))
    asyncio.create_task(jobs.sweep())
    return {"ok": True}

@app.get("/api/discover")
async def discover(genre: str | None = None):
    sl = settings.get("sliders") or {}
    with db.db() as c:
        rows = c.execute("SELECT * FROM titles ORDER BY added_at DESC LIMIT 400").fetchall()
    buckets = {}
    for r in rows:
        if genre and genre not in json.loads(r["genres"] or "[]"):
            continue
        buckets.setdefault(r["kind"], []).append(dict(r))
    out = []
    for kind, weight in sl.items():
        out += buckets.get(kind, [])[:max(1, round(weight / 100 * 12))]
    return out

@app.get("/api/genres")
async def genres():
    return settings.get("genres", [])

@app.get("/api/log")
async def watch_log(limit: int = 100):
    with db.db() as c:
        return [dict(r) for r in c.execute("SELECT * FROM watch_log ORDER BY at DESC LIMIT ?", (limit,))]

@app.get("/api/activity")
async def activity():
    with db.db() as c:
        return [dict(r) for r in c.execute("SELECT * FROM activity ORDER BY at DESC LIMIT 150")]

@app.post("/api/webhooks/plex")
async def plex_hook(req: Request):
    form = await req.form()
    if form.get("payload"):
        d = json.loads(form["payload"])
        if d.get("event") == "media.scrobble":
            md = d.get("Metadata", {})
            gid = next((g["id"].split("//")[-1] for g in md.get("Guid", []) if "imdb" in g.get("id", "")), None)
            with db.db() as c:
                c.execute("INSERT INTO watch_log(imdb_id,title,kind,source,user,percent,at) "
                          "VALUES(?,?,?,?,?,?,?)",
                          (gid, md.get("title"), md.get("type", "movie"), "plex",
                           (d.get("Account") or {}).get("title"), 100, int(time.time())))
    return {"ok": True}

@app.get("/api/settings")
async def get_settings(reveal: int = 0):
    out = {k: settings.get(k) for k in
           ("sliders", "genres", "min_seeders", "max_size_gb", "auto_grab", "vpn_mode")}
    out["urls_set"] = bool(settings.get("qbt_url"))
    if reveal:
        out["qbt_url"] = settings.get("qbt_url") or ""
    return out

@app.post("/api/settings/sliders")
async def set_sliders(body: dict):
    settings.set("sliders", {k: int(v) for k, v in body.items()})
    return {"ok": True}

@app.get("/api/stats")
async def stats():
    with db.db() as c:
        q = lambda s: c.execute(s).fetchone()[0]
        return {"queued": q("SELECT COUNT(*) FROM requests WHERE status IN ('searching','queued','downloading')"),
                "holds": q("SELECT COUNT(*) FROM requests WHERE status IN ('hold','unreleased')"),
                "completed": q("SELECT COUNT(*) FROM requests WHERE status='completed'"),
                "watched": q("SELECT COUNT(*) FROM watch_log")}

app.mount("/", StaticFiles(directory=os.path.join(os.path.dirname(__file__), "static"), html=True), name="ui")
