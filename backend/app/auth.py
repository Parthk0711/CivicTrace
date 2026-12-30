import hashlib
import hmac
import os
import re
from datetime import timedelta, datetime, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .db import DEMO, PRODUCTION, SECRET, SQLITE, database
from .models import RateLimit, User, now
from .resources import heavy_work

passwords = PasswordHasher(parallelism=1) if PRODUCTION else PasswordHasher()
bearer = OAuth2PasswordBearer(tokenUrl="/api/login")
ROLES = ("citizen", "officer", "supervisor", "admin")

def hosted_demo_passwords():
    values = {role: os.getenv(f"DEMO_{role.upper()}_PASSWORD") for role in ROLES}
    if any(not value or not 16 <= len(value) <= 128 or value == "CivicTrace2027!" for value in values.values()):
        raise RuntimeError("Set four hosted demo role passwords (16–128 characters each).")
    if len(set(values.values())) != len(values):
        raise RuntimeError("Hosted demo roles require distinct passwords.")
    return values

class Credentials(BaseModel):
    turnstile_token: str = ""
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=128)

class Registration(Credentials):
    name: str = Field(min_length=2, max_length=100)

def email_address(value):
    value = value.strip().lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
        raise HTTPException(422, "Enter a valid email address.")
    return value

def limited(session, request: Request, scope, maximum, seconds, *, shared=False):
    identity = request.client.host if request.client and not shared else "shared"
    timestamp = now()
    window = timestamp // seconds
    key = hashlib.sha256(f"{scope}:{identity}:{window}".encode()).hexdigest()
    if SQLITE:
        from sqlalchemy.dialects.sqlite import insert
    else:
        from sqlalchemy.dialects.postgresql import insert
    statement = insert(RateLimit).values(key=key, expires=(window + 1) * seconds, count=1)
    statement = statement.on_conflict_do_update(index_elements=["key"], set_={"count": RateLimit.count + 1},
                                                where=RateLimit.count < maximum)
    allowed = session.execute(statement.returning(RateLimit.count)).scalar_one_or_none()
    session.commit()
    if allowed is None:
        raise HTTPException(429, "Too many requests. Try again shortly.")

def profile(user):
    return {key: getattr(user, key) for key in ("id", "email", "name", "role", "department_id")}

def register(session, data):
    if len(data.name.strip()) < 2:
        raise HTTPException(422, "Enter your name.")
    email = email_address(data.email)
    if email.endswith("@civictrace.test"):
        raise HTTPException(422, "Use an email outside the reserved demo domain.")
    with heavy_work:
        password_hash = passwords.hash(data.password)
    from .accounts import registration
    return registration(session, data.name.strip(), email, password_hash)


def activate(session, user):
    from .mail import account_notice
    session.add(user)
    try:
        session.flush()
        account_notice(session, user, "welcome", "Welcome to CivicTrace", "welcome")
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "This email is already registered.")
    return profile(user)

def login(session, data):
    user = session.scalar(select(User).where(User.email == email_address(data.email)))
    hosted_demo = bool(PRODUCTION and DEMO and user and user.email.endswith("@civictrace.test"))
    if hosted_demo:
        configured = hosted_demo_passwords()[user.role]
        if not hmac.compare_digest(configured.encode(), data.password.encode()):
            raise HTTPException(401, "Invalid email or password.")
    try:
        with heavy_work:
            passwords.verify(user.password if user else DUMMY_HASH, data.password)
    except VerificationError:
        if not hosted_demo:
            raise HTTPException(401, "Invalid email or password.")
        # A rotated Render secret is authoritative for this isolated demo account.
        with heavy_work:
            user.password = passwords.hash(data.password)
        session.commit()
    if not user:
        raise HTTPException(401, "Invalid email or password.")
    return grant(user)


def grant(user):
    expires = datetime.now(timezone.utc) + timedelta(hours=2)
    return {
        "access_token": jwt.encode({"sub": str(user.id), "sv": user.session_version, "exp": expires, "aud": "civictrace"}, SECRET, algorithm="HS256"),
        "user": profile(user),
    }

DUMMY_HASH = passwords.hash("unused-local-placeholder")

def current_user(token=Depends(bearer), session=Depends(database)):
    try:
        claims = jwt.decode(token, SECRET, algorithms=["HS256"], audience="civictrace", options={"require": ["exp", "sub", "aud"]})
        user = session.get(User, int(claims["sub"]))
    except (jwt.PyJWTError, ValueError):
        user = None
    if user is None or claims.get("sv", 0) != user.session_version:
        raise HTTPException(401, "Sign in to continue.")
    return user

def require(user, *roles):
    if user.role not in roles:
        raise HTTPException(403, "This action is unavailable for your role.")
