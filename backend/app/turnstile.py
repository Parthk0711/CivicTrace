import hashlib
import os
import re
from datetime import datetime

import httpx
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from .db import PRODUCTION
from .models import RateLimit, now

SITEVERIFY = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


def settings():
    enabled = os.getenv("TURNSTILE_ENABLED", "0").strip().lower()
    if enabled in ("false", "0", "off"):
        return None
    site = os.getenv("TURNSTILE_SITE_KEY", "").strip()
    secret = os.getenv("TURNSTILE_SECRET_KEY", "").strip()
    host = (os.getenv("TURNSTILE_HOSTNAME") or os.getenv("RENDER_EXTERNAL_HOSTNAME") or "").strip().lower()
    testing = any(re.match(r"^[123]x0{15}", key) for key in (site, secret))
    if (enabled not in ("true", "1", "on") or not site or not secret or site == secret
            or not re.fullmatch(r"[a-z0-9.-]+", host)
            or (testing and (PRODUCTION or os.getenv("RENDER") or host not in ("localhost", "127.0.0.1")
                             or os.getenv("APP_ENV") not in ("test", "development")))):
        raise HTTPException(503, "CHALLENGE_UNAVAILABLE")
    return site, secret, host, testing


def public_settings():
    config = settings()
    return {"enabled": bool(config), "site_key": config[0] if config else None}


def verify(session, token, action):
    config = settings()
    if not config:
        return
    _, secret, host, testing = config
    if not token or not token.strip() or len(token) > 2048:
        raise HTTPException(422, "CHALLENGE_REQUIRED")
    try:
        response = httpx.post(SITEVERIFY, data={"secret": secret, "response": token}, timeout=6)
        response.raise_for_status()
        result = response.json()
        if not isinstance(result, dict):
            raise ValueError()
    except (httpx.HTTPError, ValueError):
        raise HTTPException(503, "CHALLENGE_UNAVAILABLE") from None
    if result.get("success") is not True:
        if "timeout-or-duplicate" in (result.get("error-codes") or []):
            raise HTTPException(422, "CHALLENGE_EXPIRED")
        raise HTTPException(422, "CHALLENGE_FAILED")
    # Official dummy responses use a fixed hostname, no action and a reusable dummy string.
    if testing:
        if result.get("hostname") != "example.com" or token != "XXXX.DUMMY.TOKEN.XXXX":
            raise HTTPException(422, "CHALLENGE_FAILED")
        return
    if result.get("hostname") != host or result.get("action") != action:
        raise HTTPException(422, "CHALLENGE_FAILED")
    try:
        stamp = datetime.fromisoformat(result["challenge_ts"])
        if not stamp.tzinfo or not -30 <= now() - stamp.timestamp() < 300:
            raise ValueError()
    except (ValueError, KeyError, TypeError, OverflowError, OSError):
        raise HTTPException(422, "CHALLENGE_EXPIRED") from None
    # Atomic redemption also covers simultaneous requests during network convergence.
    key = "turnstile-" + hashlib.sha256(token.encode()).hexdigest()
    session.add(RateLimit(key=key, count=1, expires=now() + 360))
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(422, "CHALLENGE_EXPIRED") from None
