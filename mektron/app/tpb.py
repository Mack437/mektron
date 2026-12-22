"""The Pirate Bay via apibay JSON, with configurable mirror fallback."""
import time, urllib.parse, httpx
import settings

class NotConfigured(Exception):
    pass

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/122 Safari/537.36"}
TRACKERS = ["udp://tracker.opentrackr.org:1337/announce", "udp://open.stealth.si:80/announce",
            "udp://tracker.torrent.eu.org:451/announce", "udp://exodus.desync.com:6969/announce",
            "udp://tracker.dler.org:6969/announce"]
CATS = {"movie": [207, 211, 201, 202], "show": [208, 209, 205, 206],
        "anime": [208, 209, 205], "audiobook": [303, 300]}
RES_BONUS = {"2160p": 26, "4k": 26, "1080p": 22, "720p": 12, "480p": 3}
SRC_BONUS = {"bluray": 14, "remux": 18, "web-dl": 12, "webdl": 12, "webrip": 8,
             "hdrip": 4, "brrip": 6, "dvdrip": 3, "cam": -8, "ts": -8}
BAD = ("sample", "trailer", "extras")

def base_urls() -> list[str]:
    raw = settings.get("tpb_url", "") or ""
    return [u.strip().rstrip("/") for u in raw.split(",") if u.strip()]

def magnet(info_hash: str, name: str) -> str:
    tr = "".join(f"&tr={urllib.parse.quote(t, safe='')}" for t in TRACKERS)
    return f"magnet:?xt=urn:btih:{info_hash}&dn={urllib.parse.quote(name)}{tr}"

async def _raw(q: str, cat: int):
    urls = base_urls()
    if not urls:
        raise NotConfigured("Pirate Bay URL not set")
    async with httpx.AsyncClient(timeout=25, headers=UA, follow_redirects=True) as cl:
        for base in urls:
            try:
                r = await cl.get(f"{base}/q.php", params={"q": q, "cat": str(cat)})
                if r.status_code != 200:
                    continue
                data = r.json()
                if isinstance(data, list) and data and data[0].get("id") != "0":
                    return data
            except Exception:
                continue
    return []

async def probe(url: str) -> dict:
    url = url.strip().rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=15, headers=UA, follow_redirects=True) as cl:
            r = await cl.get(f"{url}/q.php", params={"q": "test", "cat": "0"})
            ok = r.status_code == 200 and isinstance(r.json(), list)
        return {"url": url, "ok": ok}
    except Exception as e:
        return {"url": url, "ok": False, "error": str(e)[:120]}

def _score(t: dict, want_imdb: str | None, kind: str, max_bytes: int):
    name = (t.get("name") or "").lower()
    if kind != "audiobook" and any(b in name for b in BAD):
        return None
    size = int(t.get("size") or 0)
    if max_bytes and size > max_bytes:
        return None
    seeders = int(t.get("seeders") or 0)
    if seeders <= 0:
        return None
    s = seeders * 1.8
    if t.get("status") in ("vip", "trusted"):
        s += 12
    for k, v in RES_BONUS.items():
        if k in name:
            s += v
            break
    for k, v in SRC_BONUS.items():
        if k in name:
            s += v
            break
    if want_imdb and t.get("imdb") == want_imdb:
        s += 45
    if kind == "anime" and any(w in name for w in ("dual audio", "multi", "subbed", "dubbed", "batch")):
        s += 10
    if kind == "audiobook" and any(w in name for w in ("m4b", "mp3", "unabridged")):
        s += 15
    if kind != "audiobook" and size and size < 300 * 1024**2:
        s -= 6
    s -= size / (1024**3) * 0.35
    age_days = max(0.0, (time.time() - int(t.get("added") or 0)) / 86400)
    s += max(0.0, 4 - age_days / 180)
    return round(s, 2)

async def search(title, year, imdb_id, kind, min_seeders=3, max_size_gb=25, limit=40):
    cats = CATS.get(kind, [0])
    queries = ([imdb_id] if imdb_id else []) + [f"{title} {year}" if year else title, title]
    seen, hits = set(), []
    for q in queries:
        for cat in cats:
            for t in await _raw(q, cat):
                h = t.get("info_hash")
                if not h or h in seen:
                    continue
                if int(t.get("seeders") or 0) < min_seeders:
                    continue
                sc = _score(t, imdb_id, kind, max_size_gb * 1024**3)
                if sc is None:
                    continue
                seen.add(h)
                t["score"] = sc
                hits.append(t)
        if len(hits) >= limit:
            break
    hits.sort(key=lambda t: t["score"], reverse=True)
    return [{"hash": t["info_hash"], "name": t["name"], "size": int(t["size"]),
             "seeders": int(t["seeders"]), "leechers": int(t["leechers"]),
             "added": int(t["added"]), "category": t["category"],
             "trusted": t.get("status") in ("vip", "trusted"), "imdb": t.get("imdb") or None,
             "score": t["score"], "magnet": magnet(t["info_hash"], t["name"])} for t in hits[:limit]]

async def best(*a, **kw):
    kw["limit"] = 5
    r = await search(*a, **kw)
    return r[0] if r else None
