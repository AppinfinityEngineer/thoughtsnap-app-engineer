import secrets
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

_attempts: dict[str, deque] = defaultdict(deque)


def throttle(key: str, limit: int, seconds: int = 300) -> None:
    now = time.monotonic()
    if len(_attempts) > 10000:
        for old in list(_attempts):
            if not _attempts[old] or _attempts[old][-1] < now - seconds:
                del _attempts[old]
    history = _attempts[key]
    while history and history[0] < now - seconds:
        history.popleft()
    if len(history) >= limit:
        raise HTTPException(429, "Too many requests. Please retry in five minutes.")
    history.append(now)


def csrf_token(request: Request) -> str:
    if "csrf" not in request.session:
        request.session["csrf"] = secrets.token_urlsafe(32)
    return request.session["csrf"]


def check_csrf(request: Request, token: str) -> None:
    if not token or not secrets.compare_digest(token, str(request.session.get("csrf", ""))):
        raise HTTPException(403, "Invalid form token; reload and try again")


def require_admin(request: Request) -> None:
    if not request.session.get("admin"):
        raise HTTPException(303, headers={"Location": "/admin/login"})
