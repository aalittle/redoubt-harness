"""One gate in front of every request. The server listens on localhost, but any website open in
the same browser can send requests there, so each one is checked before anything else runs.

Written as one plain ASGI class rather than checks on each endpoint, so that a new endpoint can't
forget them. It refuses:

- a Host that is not exactly this server. DNS rebinding makes an attacker's name point at
  127.0.0.1, and the browser then calls it the same origin as us. The Host header still gives it
  away. (Starlette's TrustedHostMiddleware ignores the port, so it is not used.)
- a state-changing request without our own Origin, a CSRF token for this session, and a JSON body.
- an API request the browser says came from another site.
- a browser that did not open the link that `redoubt web` printed. Another account on the same Mac
  can reach this port too, and only the person who started the server has seen the link (ADR 0083).

It also puts the security headers on every response, refusals included.
"""

import hmac
import json
from collections.abc import Callable
from hashlib import sha256
from urllib.parse import parse_qs
from uuid import UUID

from starlette.types import ASGIApp, Message, Receive, Scope, Send

SAFE_METHODS = frozenset({"GET", "HEAD"})
MAX_BODY = 30 * 1024 * 1024  # a 20 MB bank file as base64, with room for the JSON around it
COOKIE = "redoubt_session"
DOOR_COOKIE = "redoubt_door"
DOOR_PATH = "/open"
CSRF_HEADER = "x-csrf-token"

# `frame-ancestors` matters most here: without it a page could put this one in an invisible frame
# and trick the person into clicking Approve, with a valid Origin and token.
POLICY = (
    "default-src 'none'; script-src 'self'{hashes}; style-src 'self'; img-src 'self';"
    " font-src 'self'; connect-src 'self'; form-action 'none'; base-uri 'none';"
    " frame-ancestors 'none'"
)
HEADERS = {
    "x-frame-options": "DENY",
    "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer",
    "cross-origin-resource-policy": "same-origin",
    "cross-origin-opener-policy": "same-origin",
    "cache-control": "no-store",  # what a household keeps must not stay in the browser's cache
}

NO_LINK = "this browser has not opened the link that `redoubt web` printed"
OLD_LINK = "the link is not from this start of Redoubt"
SHUT = """<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width">
<title>Open Redoubt from its link</title>
<h1>Open Redoubt from its link</h1>
<p>Look in the terminal where <code>uv run redoubt web</code> is running. It prints a link.
Open that link in this browser.</p>
<p>The link is new each time Redoubt starts. It keeps other accounts on this computer out.</p>
</html>
"""


def policy(script_hashes: tuple[str, ...] = ()) -> str:
    return POLICY.format(hashes="".join(f" '{value}'" for value in script_hashes))


def csrf_token(key: bytes, session: str) -> str:
    """Bound to one session: one from before a profile switch fails."""
    return hmac.new(key, session.encode(), sha256).hexdigest()


def read_cookies(header: str, wanted: str = COOKIE) -> list[str]:
    """Every value sent under one of our names. Browsers share cookies between all ports on
    localhost, so another local program's cookies arrive too. Python's SimpleCookie gives up on the
    whole header at the first one it can't parse, and a cookie planted under our name could come
    before ours."""
    pairs = (part.strip().partition("=") for part in header.split(";"))
    return [value for name, _, value in pairs if name == wanted]


class Guard:
    def __init__(
        self,
        app: ASGIApp,
        port: int,
        csrf_key: bytes,
        door: str,
        blocked: Callable[[str], None],
        log_id: UUID,
    ) -> None:
        self.log_id = log_id
        self.app = app
        self.hosts = frozenset({f"127.0.0.1:{port}", f"localhost:{port}"})
        self.origins = frozenset(f"http://{host}" for host in self.hosts)
        self.csrf_key = csrf_key
        self.link = f"http://127.0.0.1:{port}{DOOR_PATH}?key={door}"
        self._door = door.encode()
        # The port is in the name, because browsers share cookies between all ports of a computer.
        # Two servers would otherwise keep shutting each other's browser out.
        self.door_cookie = f"{DOOR_COOKIE}_{port}"
        # Not the link's own secret, so that the cookie can't be used as a link.
        self._pass = hmac.new(self._door, b"redoubt/door/v1", sha256).hexdigest()
        self.blocked = blocked

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            await self.app(scope, receive, send)
            return
        if scope["type"] != "http":  # no websockets: nothing here uses them
            self.blocked("a websocket was refused")
            await send({"type": "websocket.close", "code": 1008})
            return
        refusal = self.refusal(scope)
        if refusal is not None:
            status, why = refusal
            self.blocked(why)
            await _refuse(send, status, why)
            return
        if scope["path"] == DOOR_PATH and scope["method"] == "GET":
            if self._opens(scope):
                await self._let_in(send)
                return
            self.blocked(OLD_LINK)
            await _shut(send, scope)
            return
        if not self._is_in(scope):
            self.blocked(NO_LINK)
            await _shut(send, scope)
            return
        await self.app(scope, receive, _with_headers(send))

    def _opens(self, scope: Scope) -> bool:
        given = parse_qs(scope["query_string"].decode("latin-1")).get("key", [])
        return len(given) == 1 and hmac.compare_digest(given[0].encode(), self._door)

    def _is_in(self, scope: Scope) -> bool:
        cookies = "; ".join(
            value.decode("latin-1") for name, value in scope["headers"] if name.lower() == b"cookie"
        )
        return any(
            hmac.compare_digest(value.encode(), self._pass.encode())
            for value in read_cookies(cookies, self.door_cookie)
        )

    async def _let_in(self, send: Send) -> None:
        """Keep the pass in the browser, and move on to an address without the secret in it."""
        # No max-age: the browser forgets it when it closes. It is worth nothing after a restart.
        cookie = f"{self.door_cookie}={self._pass}; HttpOnly; SameSite=Strict; Path=/"
        guarded = _with_headers(send)
        await guarded(
            {
                "type": "http.response.start",
                "status": 303,
                "headers": [
                    (b"location", b"/"),
                    (b"set-cookie", cookie.encode()),
                    (b"content-length", b"0"),
                ],
            }
        )
        await guarded({"type": "http.response.body", "body": b""})

    def refusal(self, scope: Scope) -> tuple[int, str] | None:
        headers: dict[str, str] = {}
        for raw_name, raw_value in scope["headers"]:
            name = raw_name.decode("latin-1").lower()
            if name in headers and name != "cookie":
                return 400, "a header was sent twice"
            joined = f"{headers[name]}; " if name in headers else ""
            headers[name] = joined + raw_value.decode("latin-1")

        if headers.get("host") not in self.hosts:
            return 421, "the Host header is not this server"
        site = headers.get("sec-fetch-site", "none")  # browsers send it; other clients may not
        if scope["path"].startswith("/api") and site not in ("same-origin", "none"):
            return 403, "the request came from another site"
        if scope["method"] in SAFE_METHODS:
            return None

        if headers.get("origin") not in self.origins:
            return 403, "the Origin header is not this server"
        given = headers.get(CSRF_HEADER, "").encode()
        if not any(
            hmac.compare_digest(given, csrf_token(self.csrf_key, cookie).encode())
            for cookie in read_cookies(headers.get("cookie", ""))
        ):
            return 403, "the CSRF token is missing or wrong; reload the page"
        if headers.get("content-type", "").split(";")[0].strip() != "application/json":
            return 415, "the body must be JSON"
        if "transfer-encoding" in headers:  # it overrides the length, so the limit would not hold
            return 411, "the request has no length"
        length = headers.get("content-length", "")
        if not length.isascii() or not length.isdigit():
            return 411, "the request has no length"
        if len(length) > 12 or int(length) > MAX_BODY:
            return 413, "the request is too large"
        return None


def _with_headers(send: Send) -> Send:
    async def wrapped(message: Message) -> None:
        if message["type"] == "http.response.start":
            have = {name.lower() for name, _ in message.get("headers", [])}
            extra = {"content-security-policy": policy(), **HEADERS}
            message["headers"] = [
                *message.get("headers", []),
                *((n.encode(), v.encode()) for n, v in extra.items() if n.encode() not in have),
            ]
        await send(message)

    return wrapped


async def _shut(send: Send, scope: Scope) -> None:
    """For a browser with no pass. The page shows its own banner for "locked"."""
    if scope["path"].startswith("/api"):
        why = "Open the link that `redoubt web` printed in its terminal."
        await _refuse(send, 403, why, trouble="locked")
        return
    body = SHUT.encode()
    guarded = _with_headers(send)
    headers = [
        (b"content-type", b"text/html; charset=utf-8"),
        (b"content-length", str(len(body)).encode()),
        (b"connection", b"close"),  # a body may not have been read
    ]
    await guarded({"type": "http.response.start", "status": 403, "headers": headers})
    await guarded(
        {"type": "http.response.body", "body": b"" if scope["method"] == "HEAD" else body}
    )


async def _refuse(send: Send, status: int, why: str, trouble: str | None = None) -> None:
    body = json.dumps(
        {"error": why} if trouble is None else {"error": why, "trouble": trouble}
    ).encode()
    start: Message = {
        "type": "http.response.start",
        "status": status,
        "headers": [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode()),
            (b"connection", b"close"),  # the body was not read, so don't reuse the connection
        ],
    }
    guarded = _with_headers(send)
    await guarded(start)
    await guarded({"type": "http.response.body", "body": body})
