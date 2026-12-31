"""Who may talk to the server.

    this PC        no key needed
    other devices  open /?key=... once; a cookie keeps them signed in

Both also have to pass the Host check. A page on the internet can point its own domain at
this machine (DNS rebinding) and would then count as the same origin, but it cannot make the
browser send an IP address or `localhost` as the Host.
"""
import hmac
import ipaddress
import os
import re
import secrets
from http.cookies import CookieError, SimpleCookie

COOKIE = "er_key"
YEAR = 365 * 24 * 3600
HOST = re.compile(r"(\[[0-9a-f:.]+\]|[^:\[\]/@?#\s]+)(?::\d+)?", re.I)

# The CSP also makes the browser refuse any request to another site.
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                               "object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


def load_key(folder):
    path = os.path.join(folder, "access-key")
    try:
        with open(path, encoding="ascii") as f:
            key = f.read().strip()
        if len(key) >= 16:
            return key
    except (OSError, ValueError):
        pass                        # first start
    key = secrets.token_hex(16)
    os.makedirs(folder, mode=0o700, exist_ok=True)
    with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="ascii") as f:
        f.write(key + "\n")
    return key


def ip_address(text):
    try:
        return ipaddress.ip_address(text)
    except ValueError:
        return None


class Access:
    def __init__(self, folder):
        self.key = load_key(folder)
        extra = os.environ.get("ER_MAP_HOSTS", "").lower().split(",")
        self.names = {"localhost", *filter(None, map(str.strip, extra))}

    @staticmethod
    def is_local(address):
        ip = ip_address(address)
        return bool(ip) and (getattr(ip, "ipv4_mapped", None) or ip).is_loopback

    def knows_host(self, header):
        match = HOST.fullmatch(header or "")
        return bool(match) and (match[1].lower() in self.names or ip_address(match[1].strip("[]")) is not None)

    def is_key(self, text):
        return hmac.compare_digest(text.encode(), self.key.encode())

    def signed_in(self, cookies):
        try:
            cookie = SimpleCookie(cookies or "").get(COOKIE)
        except CookieError:
            return False
        return cookie is not None and self.is_key(cookie.value)

    def refusal(self, method, headers):
        """-> (status, text) for what no device may send, or None."""
        host = headers.get("Host")
        if not self.knows_host(host):
            return 403, "unknown host"
        if method not in ("GET", "HEAD"):
            if headers.get("Origin") not in (None, f"http://{host}"):
                return 403, "cross-site request"
            if headers.get_content_type() != "application/json":
                return 415, "json only"
        return None

    def sign_in_cookie(self):
        return f"{COOKIE}={self.key}; Path=/; HttpOnly; SameSite=Lax; Max-Age={YEAR}"
