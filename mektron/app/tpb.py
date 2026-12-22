import time, urllib.parse, httpx
import settings

class NotConfigured(Exception):
    pass

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/122 Safari/537.36"}

def base_urls() -> list[str]:
    raw = settings.get("tpb_url", "") or ""
    return [u.strip().rstrip("/") for u in raw.split(",") if u.strip()]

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
