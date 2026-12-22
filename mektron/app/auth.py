import hashlib, hmac, secrets, time
import settings

COOKIE = "mektron_session"
MAX_AGE = 30 * 86400
ITER = 200_000

def _secret() -> bytes:
    s = settings.get("_cookie_secret")
    if not s:
        s = secrets.token_hex(32)
        settings.set("_cookie_secret", s)
    return s.encode()

def _hash(pw: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, ITER)
    return salt.hex() + ":" + dk.hex()

def set_pw(pw: str):
    settings.set("_pw_hash", _hash(pw))

def configured() -> bool:
    return bool(settings.get("_pw_hash"))

def verify(pw: str) -> bool:
    stored = settings.get("_pw_hash")
    if not stored:
        return False
    salt_hex, want = stored.split(":", 1)
    got = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt_hex), ITER)
    return hmac.compare_digest(got.hex(), want)

def issue() -> str:
    exp = int(time.time()) + MAX_AGE
    sig = hmac.new(_secret(), str(exp).encode(), hashlib.sha256).hexdigest()
    return f"{exp}.{sig}"

def valid(token: str | None) -> bool:
    if not token or "." not in token:
        return False
    exp, sig = token.rsplit(".", 1)
    if not exp.isdigit() or int(exp) < time.time():
        return False
    return hmac.compare_digest(sig, hmac.new(_secret(), exp.encode(), hashlib.sha256).hexdigest())
