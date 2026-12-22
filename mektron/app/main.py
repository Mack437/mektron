import asyncio, json, os, time
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.staticfiles import StaticFiles
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from pydantic import BaseModel

import db, settings, auth, imdb, tpb, downloader, jobs, media_servers

sched = AsyncIOScheduler()
OPEN = {"/api/health", "/api/auth", "/api/auth/setup", "/api/auth/unlock", "/api/webhooks/plex"}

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
async def ingress(request: Request, call_next):
    prefix = request.headers.get("x-ingress-path", "").rstrip("/")
    if prefix and request.scope["path"].startswith(prefix):
        request.scope["root_path"] = prefix
        request.scope["path"] = request.scope["path"][len(prefix):] or "/"
    return await call_next(request)

@app.middleware("http")
async def gate(request: Request, call_next):
    path = request.scope["path"]
    if path.startswith("/api/") and path not in OPEN:
        if not auth.valid(request.cookies.get(auth.COOKIE)):
            from fastapi.responses import JSONResponse
            return JSONResponse({"detail": "locked", "configured": auth.configured()}, status_code=401)
    return await call_next(request)

class Req(BaseModel):
    imdb_id: str | None = None
    kind: str = "movie"
    hold: bool = False

class Pw(BaseModel):
    password: str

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
async def auth_unlock(body: Pw):
    if not auth.verify(body.password):
        raise HTTPException(401, "wrong password")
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
