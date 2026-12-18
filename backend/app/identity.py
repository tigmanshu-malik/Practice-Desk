import hashlib
import hmac
import os
import secrets
import time
from typing import Annotated
from uuid import uuid4

import jwt
from cryptography.exceptions import InvalidKey
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.config import get_settings
from app.db import Store, database

router = APIRouter(prefix="/auth", tags=["identity"])
DB = Annotated[Store, Depends(database)]
ACCESS_SECONDS = 900
SESSION_SECONDS = 7 * 86400
COOKIE = "pd_refresh"
ISSUER = "practice-desk"


def new_id():
    return str(uuid4())


def now():
    return int(time.time())


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def password_hash(password):
    kdf = Argon2id(salt=os.urandom(16), length=32, iterations=2, lanes=1, memory_cost=19456)
    return kdf.derive_phc_encoded(password.encode())


DUMMY_HASH = password_hash(secrets.token_hex(32))


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    password: str = Field(min_length=12, max_length=128)

    @field_validator("email", mode="before")
    @classmethod
    def canonical(cls, value):
        return value.strip().lower() if isinstance(value, str) else value


@router.post("/register", status_code=201)
def register(body: Credentials, db: DB):
    user_id = new_id()
    row = db.one("""INSERT INTO users(id,email,password_hash,created_at) VALUES (?,?,?,?)
                    ON CONFLICT(email) DO NOTHING RETURNING id,email""",
                 (user_id, body.email, password_hash(body.password), now()))
    if row is None:
        raise HTTPException(409, "Email is already registered")
    return row


def session_result(response, user_id, session_id, refresh, expires_at):
    settings = get_settings()
    response.headers["Cache-Control"] = "no-store"
    response.set_cookie(COOKIE, refresh, httponly=True, secure=settings.app_env != "development" and settings.app_env != "test",
                        samesite="strict", path=settings.api_v1_prefix + "/auth", max_age=max(0, expires_at-now()))
    token = jwt.encode({"iss": ISSUER, "aud": "practice-desk-api", "sub": user_id, "sid": session_id,
                        "iat": now(), "exp": min(now()+ACCESS_SECONDS, expires_at)},
                       settings.secret_key, algorithm="HS256")
    return {"access_token": token, "token_type": "bearer", "expires_in": min(ACCESS_SECONDS, expires_at-now())}


def count_attempt(db, scope, value):
    key = hmac.new(get_settings().secret_key.encode(), (scope+value).encode(), hashlib.sha256).hexdigest()
    stamp = now()
    row = db.one("""INSERT INTO login_windows(key_hash,started_at,attempts) VALUES (?,?,1)
                    ON CONFLICT(key_hash) DO UPDATE SET
                      attempts=CASE WHEN login_windows.started_at<=? THEN 1 ELSE login_windows.attempts+1 END,
                      started_at=CASE WHEN login_windows.started_at<=? THEN excluded.started_at ELSE login_windows.started_at END
                    RETURNING attempts""", (key, stamp, stamp-300, stamp-300))
    return row["attempts"]


@router.post("/login")
def login(body: Credentials, request: Request, response: Response, db: DB):
    host = request.client.host if request.client else "unknown"
    if count_attempt(db, "ip:", host) > 60 or count_attempt(db, "email:", body.email) > 10:
        return JSONResponse({"detail": "Try again in five minutes"}, 429, headers={"Retry-After": "300"})
    user = db.one("SELECT * FROM users WHERE email=?", (body.email,))
    try:
        Argon2id.verify_phc_encoded(body.password.encode(), user["password_hash"] if user else DUMMY_HASH)
    except InvalidKey:
        return JSONResponse({"detail": "Invalid credentials"}, 401)
    if not user or not user["active"]:
        return JSONResponse({"detail": "Invalid credentials"}, 401)
    sid, refresh, expiry = new_id(), secrets.token_urlsafe(48), now()+SESSION_SECONDS
    db.run("INSERT INTO sessions(id,user_id,refresh_hash,expires_at) VALUES (?,?,?,?)",
           (sid, user["id"], digest(refresh), expiry))
    return session_result(response, user["id"], sid, refresh, expiry)


def cookie_request(request: Request, x_practice_session: Annotated[str | None, Header()] = None):
    if x_practice_session != "1":
        raise HTTPException(403, "Session header required")
    return digest(request.cookies.get(COOKIE, ""))


CookieHash = Annotated[str, Depends(cookie_request)]


@router.post("/refresh")
def refresh_session(old: CookieHash, response: Response, db: DB):
    refresh = secrets.token_urlsafe(48)
    row = db.one("""UPDATE sessions SET refresh_hash=? WHERE refresh_hash=? AND expires_at>?
                    AND EXISTS (SELECT 1 FROM users WHERE users.id=sessions.user_id AND active=1)
                    RETURNING id,user_id,expires_at""", (digest(refresh), old, now()))
    if not row:
        raise HTTPException(401, "Session expired")
    return session_result(response, row["user_id"], row["id"], refresh, row["expires_at"])


Bearer = Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))]


def actor(db: DB, credentials: Bearer):
    try:
        claims = jwt.decode(credentials.credentials if credentials else "", get_settings().secret_key,
                            algorithms=["HS256"], issuer=ISSUER, audience="practice-desk-api",
                            options={"require": ["exp", "iat", "sub", "sid"]})
    except jwt.InvalidTokenError:
        raise HTTPException(401, "Sign in required")
    row = db.one("""SELECT u.id,u.email,s.id AS session_id FROM sessions s JOIN users u ON u.id=s.user_id
                    WHERE s.id=? AND u.id=? AND u.active=1 AND s.expires_at>?""",
                 (claims["sid"], claims["sub"], now()))
    if not row:
        raise HTTPException(401, "Session expired")
    return row


Actor = Annotated[dict, Depends(actor)]


@router.get("/me")
def me(user: Actor):
    return {"id": user["id"], "email": user["email"]}


@router.post("/logout", status_code=204)
def logout(old: CookieHash, response: Response, db: DB):
    db.run("DELETE FROM sessions WHERE refresh_hash=?", (old,))
    response.delete_cookie(COOKIE, path=get_settings().api_v1_prefix + "/auth")
    response.headers["Cache-Control"] = "no-store"
    response.status_code = 204
    return response
