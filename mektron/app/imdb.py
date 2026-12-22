"""IMDb resolution. Suggestion API for search, Cinemeta for metadata."""
import re, datetime as dt, httpx

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/122 Safari/537.36"}
SUGGEST = "https://v3.sg.media-imdb.com/suggestion/x/{q}.json"
CINEMETA = "https://v3-cinemeta.strem.io/meta/{kind}/{imdb}.json"
ID_RE = re.compile(r"(tt\d{5,9})")

KIND_MAP = {"movie": "movie", "tvMovie": "movie", "short": "movie", "tvShort": "movie",
            "video": "movie", "tvSeries": "show", "tvMiniSeries": "show", "tvSpecial": "show"}

def parse_imdb(text: str) -> str | None:
    m = ID_RE.search(text or "")
    return m.group(1) if m else None

async def search(query: str):
    q = query.strip().lower().replace(" ", "_")
    async with httpx.AsyncClient(timeout=15, headers=UA) as cl:
        r = await cl.get(SUGGEST.format(q=q))
        r.raise_for_status()
        out = []
        for d in r.json().get("d", []):
            if not d.get("id", "").startswith("tt"):
                continue
            kind = KIND_MAP.get(d.get("qid") or "")
            if not kind:
                continue
            out.append({"imdb_id": d["id"], "title": d.get("l"),
                        "year": (d.get("y") or 0) or None,
                        "kind": "anime" if "anime" in (d.get("s") or "").lower() else kind,
                        "poster": (d.get("i") or {}).get("imageUrl"),
                        "rank": d.get("rank", 999999)})
        out.sort(key=lambda x: x["rank"])
        return out

def parse_date(rel: str | None) -> dt.date | None:
    if not rel:
        return None
    s = str(rel).strip()
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        try:
            return dt.date(int(m[1]), int(m[2]), int(m[3]))
        except ValueError:
            return None
    m = re.match(r"(\d{1,2}) (\w{3}) (\d{4})", s)
    if m:
        try:
            return dt.datetime.strptime(f"{m[1]} {m[2]} {m[3]}", "%d %b %Y").date()
        except ValueError:
            return None
    m = re.match(r"(\d{4})", s)
    if m:
        return dt.date(int(m[1]), 1, 1)
    return None

def is_future(rel: str | None) -> bool:
    d = parse_date(rel)
    return bool(d and d > dt.date.today())

async def meta(imdb_id: str, kind: str):
    cm_kind = "series" if kind in ("show", "anime") else "movie"
    async with httpx.AsyncClient(timeout=20, headers=UA) as cl:
        r = await cl.get(CINEMETA.format(kind=cm_kind, imdb=imdb_id))
        r.raise_for_status()
        m = (r.json() or {}).get("meta") or {}
    if not m:
        raise ValueError(f"no metadata for {imdb_id}")
    rel = m.get("released") or m.get("releaseInfo") or ""
    year = m.get("year")
    runtime = (m.get("runtime") or "").replace(" min", "").strip()
    rating = str(m.get("imdbRating") or "")
    return {"imdb_id": imdb_id, "kind": kind, "title": m.get("name") or imdb_id,
            "year": int(year) if str(year or "").isdigit() else None,
            "poster": m.get("poster"), "backdrop": m.get("background"),
            "overview": m.get("description") or "",
            "genres": m.get("genres") or m.get("genre") or [],
            "runtime": int(runtime) if runtime.isdigit() else None,
            "rating": float(rating) if rating.replace(".", "").isdigit() else None,
            "release_date": rel, "released": not is_future(rel)}
