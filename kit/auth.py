"""Opaque server-side sessions. Only their hashes are stored in the database."""
import hashlib
import os
import re
import secrets
import sqlite3
from contextlib import contextmanager
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from .config import registration_open
from .storage import DAY, PERIOD, PLANS, db, now, refresh, user_view

router = APIRouter(prefix="/api")
COOKIE = "fold_session"
LIFETIME = 7 * DAY
EMAIL = re.compile(r"[a-z0-9_.+%-]{1,64}@[a-z0-9-]+(?:\.[a-z0-9-]+)+", re.ASCII)


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Credentials(Payload):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=10, max_length=128)


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    key = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt),
                         n=32768, r=8, p=1, maxmem=64 << 20, dklen=32)
    return salt + "." + key.hex()


def limit(key, count, interval):
    stamp = now()
    with db(write=True) as conn:
        conn.execute("DELETE FROM attempts WHERE resets<=?", (stamp,))
        conn.execute("""INSERT INTO attempts(key,count,resets) VALUES(?,1,?)
                     ON CONFLICT(key) DO UPDATE SET count=count+1""",
                     (key, stamp + interval))
        used = conn.execute("SELECT count FROM attempts WHERE key=?", (key,)).fetchone()[0]
    if used > count:
        raise HTTPException(429, "操作过于频繁，请稍后再试")


def csrf(token):
    return digest("csrf-v1:" + token)


@contextmanager
def authorized(request, *, admin=False):
    token = request.cookies.get(COOKIE, "")
    if request.method != "GET":
        supplied = request.headers.get("x-csrf-token", "")
        if not secrets.compare_digest(supplied.encode(), csrf(token).encode()):
            raise HTTPException(403, "安全令牌已失效，请刷新页面")
    with db(write=True) as conn:
        row = conn.execute("""SELECT user_id FROM sessions WHERE token_hash=? AND expires>?""",
                           (digest(token), now())).fetchone()
        if not row:
            raise HTTPException(401, "请先登录")
        user = refresh(conn, row[0])
        if user["disabled"] or (admin and user["role"] != "admin"):
            raise HTTPException(403, "没有此操作权限")
        yield conn, user


def establish(conn, uid, request, response):
    conn.execute("DELETE FROM sessions WHERE expires<=? OR token_hash=?",
                 (now(), digest(request.cookies.get(COOKIE, ""))))
    token = secrets.token_urlsafe(32)
    conn.execute("INSERT INTO sessions VALUES(?,?,?)", (digest(token), uid, now()+LIFETIME))
    response.set_cookie(COOKIE, token, max_age=LIFETIME, httponly=True, samesite="lax",
                        secure=os.getenv("APP_ORIGIN", "").startswith("https://"))
    return {"user": user_view(refresh(conn, uid)), "csrf": csrf(token)}


def check_input(body, request):
    email = body.email.strip().lower()
    if not EMAIL.fullmatch(email) or not body.password.strip():
        raise HTTPException(422, "邮箱或密码格式有误")
    limit("ip:" + digest(request.client.host if request.client else "unknown"), 30, 60)
    limit("email:" + digest(email), 10, 300)
    return email


@router.post("/register", status_code=201)
def register(body: Credentials, request: Request, response: Response):
    if not registration_open():
        raise HTTPException(403, "此站点已关闭自助注册，请联系管理员开通账号")
    email = check_input(body, request)
    hashed = password_hash(body.password)
    with db(write=True) as conn:
        try:
            uid = conn.execute("""INSERT INTO users(email,password,created,period_end,remaining)
                          VALUES(?,?,?,?,?)""",
                          (email, hashed, now(), now()+PERIOD, PLANS["free"]["quota"])).lastrowid
        except sqlite3.IntegrityError:
            raise HTTPException(409, "此邮箱已注册，请登录") from None
        return establish(conn, uid, request, response)


@router.post("/login")
def login(body: Credentials, request: Request, response: Response):
    email = check_input(body, request)
    with db() as conn:
        row = conn.execute("SELECT password FROM users WHERE email=?", (email,)).fetchone()
    hashed = row[0] if row else ("0" * 32 + "." + "0" * 64)
    if not secrets.compare_digest(password_hash(body.password, hashed.split(".")[0]), hashed):
        raise HTTPException(401, "邮箱或密码不正确")
    with db(write=True) as conn:
        user = conn.execute("SELECT * FROM users WHERE email=? AND password=? AND disabled=0",
                            (email, hashed)).fetchone()
        if not user:
            raise HTTPException(401, "账号不可用")
        return establish(conn, user["id"], request, response)


@router.get("/me")
def me(request: Request):
    if not request.cookies.get(COOKIE):
        return {"user": None}
    with authorized(request) as (_, user):
        return {"user": user_view(user), "csrf": csrf(request.cookies[COOKIE])}


@router.post("/logout")
def logout(request: Request, response: Response):
    with authorized(request) as (conn, _):
        conn.execute("DELETE FROM sessions WHERE token_hash=?", (digest(request.cookies[COOKIE]),))
    response.delete_cookie(COOKIE, httponly=True, samesite="lax")
    return {"ok": True}


class ChangePassword(Payload):
    current_password: str = Field(min_length=10, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)


@router.get("/account/security")
def security_info(request: Request):
    with authorized(request) as (conn, user):
        current = digest(request.cookies[COOKIE])
        row = conn.execute("""SELECT COUNT(*) AS sessions,
                       MAX(CASE WHEN token_hash=? THEN expires END) AS expires
                       FROM sessions WHERE user_id=? AND expires>?""", (current, user["id"], now())).fetchone()
        return dict(row)


@router.post("/account/revoke-others")
def revoke_other_sessions(request: Request):
    with authorized(request) as (conn, user):
        count = conn.execute("DELETE FROM sessions WHERE user_id=? AND token_hash<>? AND expires>?",
                             (user["id"], digest(request.cookies[COOKIE]), now())).rowcount
        return {"revoked": count}


@router.post("/account/password")
def change_password(body: ChangePassword, request: Request, response: Response):
    if not body.new_password.strip() or body.new_password == body.current_password:
        raise HTTPException(422, "请设置一个与旧密码不同的新密码")
    with authorized(request) as (_, user):
        uid, old = user["id"], user["password"]
    limit(f"password:{uid}", 5, 300)
    if not secrets.compare_digest(password_hash(body.current_password, old.split(".")[0]), old):
        raise HTTPException(403, "当前密码不正确")
    replacement = password_hash(body.new_password)
    # Hash outside the SQLite writer lock, then recheck the session in the write transaction.
    with authorized(request) as (conn, user):
        if user["id"] != uid or user["password"] != old:
            raise HTTPException(409, "账号已变更，请重新登录")
        conn.execute("UPDATE users SET password=? WHERE id=?", (replacement, uid))
        conn.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
        return establish(conn, uid, request, response)
