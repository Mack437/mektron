import json, os, urllib.parse, httpx
import settings
from db import log

class Qbt:
    def __init__(self):
        self.url = settings.get("qbt_url", "").rstrip("/")
        self.user = settings.get("qbt_user", "admin")
        self.pw = settings.get("qbt_pass", "")
        self.cl = httpx.AsyncClient(timeout=30, follow_redirects=True,
                                    headers={"Referer": self.url or "http://localhost:8080"})

    async def _ensure(self):
        if (await self.cl.get(f"{self.url}/api/v2/app/version")).status_code == 200:
            return
        await self.cl.post(f"{self.url}/api/v2/auth/login",
                           data={"username": self.user, "password": self.pw})
        if (await self.cl.get(f"{self.url}/api/v2/app/version")).status_code != 200:
            raise RuntimeError("qBittorrent login failed")

    async def add(self, mg: str, save_path: str, category: str):
        await self._ensure()
        r = await self.cl.post(f"{self.url}/api/v2/torrents/add", data={
            "urls": mg, "savepath": save_path, "category": category, "paused": "false"})
        r.raise_for_status()
        return r.text.strip() == "Ok."

    async def info(self, h: str):
        await self._ensure()
        r = await self.cl.get(f"{self.url}/api/v2/torrents/info", params={"hashes": h})
        d = r.json()
        return d[0] if d else None

    async def delete(self, h: str):
        await self._ensure()
        await self.cl.post(f"{self.url}/api/v2/torrents/delete",
                           data={"hashes": h, "deleteFiles": "true"})

    async def apply_proxy(self):
        mode = settings.get("vpn_mode", "vpn")
        host, port = socks_endpoint()
        await self._ensure()
        await self.cl.post(f"{self.url}/api/v2/app/setPreferences", data={"json": json.dumps({
            "proxy_type": "socks5" if mode == "tor" else "none",
            "proxy_ip": host, "proxy_port": port, "proxy_auth_enabled": False,
            "proxy_torrents_only": False, "dht": mode != "tor",
            "pex": mode != "tor", "lsd": mode != "tor"})})

def socks_endpoint():
    u = urllib.parse.urlparse(settings.get("tor_socks", "socks5://127.0.0.1:9050"))
    return u.hostname or "127.0.0.1", u.port or 9050

def target_path(kind):
    return settings.get({"movie": "movie_path", "show": "show_path",
                         "anime": "anime_path", "audiobook": "audiobook_path"}[kind],
                        "/share/mektron")

async def push(hit: dict, kind: str):
    dest = os.path.join(target_path(kind), ".incoming")
    os.makedirs(dest, exist_ok=True)
    if not await Qbt().add(hit["magnet"], dest, kind):
        raise RuntimeError("qBittorrent rejected the magnet")
    log("info", f"grabbed {hit['name']} ({hit['seeders']} seeders)")
    return True
