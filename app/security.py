from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time
from collections import defaultdict, deque

SESSION_COOKIE = "housing_session"
SESSION_MAX_AGE_SECONDS = 14 * 24 * 60 * 60
LOGIN_MAX_ATTEMPTS = 10
LOGIN_WINDOW_SECONDS = 300
CAPTURE_PURPOSE = b"idealista-bookmarklet-v1"


def _key(username: str, password: str) -> bytes:
    return hashlib.sha256(
        f"housing-session-v1:{username}:{password}".encode()
    ).digest()


def issue_session(username: str, password: str, now: float | None = None) -> str:
    expires = int((now if now is not None else time.time()) + SESSION_MAX_AGE_SECONDS)
    payload = f"{username}|{expires}".encode()
    signature = hmac.new(_key(username, password), payload, hashlib.sha256).digest()
    return (
        base64.urlsafe_b64encode(payload).decode().rstrip("=")
        + "."
        + base64.urlsafe_b64encode(signature).decode().rstrip("=")
    )


def _unpad(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def verify_session(token: str, username: str, password: str) -> bool:
    try:
        encoded_payload, encoded_signature = token.split(".", 1)
        payload = _unpad(encoded_payload)
        signature = _unpad(encoded_signature)
    except (ValueError, TypeError):
        return False
    expected = hmac.new(_key(username, password), payload, hashlib.sha256).digest()
    if not hmac.compare_digest(signature, expected):
        return False
    try:
        token_user, expires_text = payload.decode().rsplit("|", 1)
        expires = int(expires_text)
    except (ValueError, UnicodeDecodeError):
        return False
    return secrets.compare_digest(token_user, username) and time.time() < expires


def issue_capture_token(username: str, password: str) -> str:
    return hmac.new(_key(username, password), CAPTURE_PURPOSE, hashlib.sha256).hexdigest()


def verify_capture_token(token: str, username: str, password: str) -> bool:
    expected = issue_capture_token(username, password)
    return secrets.compare_digest(token, expected)


class LoginThrottle:
    def __init__(self) -> None:
        self._failures: dict[str, deque[float]] = defaultdict(deque)

    def _prune(self, client: str, now: float) -> deque[float]:
        attempts = self._failures[client]
        while attempts and attempts[0] <= now - LOGIN_WINDOW_SECONDS:
            attempts.popleft()
        return attempts

    def blocked(self, client: str) -> bool:
        return len(self._prune(client, time.time())) >= LOGIN_MAX_ATTEMPTS

    def record_failure(self, client: str) -> None:
        self._prune(client, time.time()).append(time.time())

    def reset(self, client: str) -> None:
        self._failures.pop(client, None)

    def retry_after(self, client: str) -> int:
        attempts = self._prune(client, time.time())
        if not attempts:
            return 0
        return max(1, int(attempts[0] + LOGIN_WINDOW_SECONDS - time.time()))
