"""Sandbox billing. Never accepts cards or talks to a financial institution."""
import hashlib
import hmac
import os
import secrets
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import Field, ValidationError

from .auth import Payload, authorized
from .storage import db, now, refresh, user_view, PLANS, PERIOD

router = APIRouter(prefix="/api/billing")
ORDER_TTL = 900


def sandbox():
    return os.getenv("BILLING_MODE", "sandbox") == "sandbox"


def require_sandbox():
    if not sandbox():
        raise HTTPException(403, "已关闭支付演示")


def expire(conn):
    conn.execute("UPDATE orders SET status='expired' WHERE status='pending' AND created<=?",
                 (now() - ORDER_TTL,))


def public_order(row):
    return {key: row[key] for key in ("id", "plan", "amount", "currency", "status", "created", "paid")}


@router.get("/orders")
def orders(request: Request):
    with authorized(request) as (conn, user):
        expire(conn)
        return [public_order(row) for row in conn.execute(
            "SELECT * FROM orders WHERE user_id=? ORDER BY rowid DESC LIMIT 30", (user["id"],))]


@router.post("/orders")
def create(request: Request):
    require_sandbox()
    with authorized(request) as (conn, user):
        if user["plan"] == "pro":
            raise HTTPException(409, "专业版已生效，到期后可再次开通")
        expire(conn)
        uid = user["id"]
        row = conn.execute("SELECT * FROM orders WHERE user_id=? AND status='pending'", (uid,)).fetchone()
        if not row:
            order_id = secrets.token_hex(12)
            conn.execute("""INSERT INTO orders(id,user_id,plan,amount,currency,status,created)
                         VALUES(?,?,'pro',?,'CNY','pending',?)""",
                         (order_id, uid, PLANS["pro"]["price"], now()))
            row = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
        return public_order(row)


def settle(conn, order_id, event_id, amount, uid=None):
    """The event and membership changes commit together, also across retries."""
    row = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    if not row or (uid is not None and uid != row["user_id"]):
        raise HTTPException(404, "没有此订单")
    uid = row["user_id"]
    if row["amount"] != amount or row["currency"] != "CNY" or row["plan"] != "pro":
        raise HTTPException(409, "支付信息与订单不符")
    if row["status"] == "paid":
        return user_view(refresh(conn, uid))
    if row["status"] != "pending" or row["created"] + ORDER_TTL <= now():
        raise HTTPException(409, "订单已失效，请重新创建")
    if conn.execute("SELECT 1 FROM orders WHERE event_id=?", (event_id,)).fetchone():
        raise HTTPException(409, "事件编号重复")
    user = refresh(conn, uid)
    if user["disabled"] or user["plan"] != "free":
        raise HTTPException(409, "当前账号无法开通")
    stamp = now()
    conn.execute("UPDATE orders SET status='paid', event_id=?, paid=? WHERE id=?",
                 (event_id, stamp, order_id))
    conn.execute("UPDATE users SET plan='pro',remaining=?,period_end=? WHERE id=?",
                 (PLANS["pro"]["quota"], stamp+PERIOD, uid))
    return user_view(refresh(conn, uid))


@router.post("/orders/{order_id}/confirm")
def confirm(order_id: str, request: Request):
    require_sandbox()
    with authorized(request) as (conn, user):
        return settle(conn, order_id, "ui_" + order_id, PLANS["pro"]["price"], user["id"])


@router.post("/orders/{order_id}/cancel")
def cancel(order_id: str, request: Request):
    with authorized(request) as (conn, user):
        expire(conn)
        updated = conn.execute("""UPDATE orders SET status='cancelled'
                  WHERE id=? AND user_id=? AND status='pending'""", (order_id, user["id"]))
        if not updated.rowcount:
            raise HTTPException(409, "没有可取消的订单")
        return {"ok": True}


class Event(Payload):
    event_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,80}$")
    order_id: str = Field(pattern=r"^[a-f0-9]{24}$")
    amount: int = Field(gt=0)
    currency: Literal["CNY"]
    status: Literal["paid"]


@router.post("/sandbox-hook")
async def webhook(request: Request):
    """Server-to-server example using a private test protocol, disabled by default."""
    require_sandbox()
    key = os.getenv("SANDBOX_WEBHOOK_SECRET", "")
    if len(key) < 32:
        raise HTTPException(403, "沙盒回调未启用")
    stamp = request.headers.get("x-timestamp", "")
    sig = request.headers.get("x-signature", "")
    raw = await request.body()
    expected = hmac.new(key.encode(), stamp.encode() + b"." + raw, hashlib.sha256).hexdigest()
    if (len(stamp) != 10 or not stamp.isascii() or not stamp.isdigit() or
            abs(now() - int(stamp)) > 300 or not hmac.compare_digest(sig.encode(), expected.encode())):
        raise HTTPException(403, "回调验签失败")
    try:
        event = Event.model_validate_json(raw)
    except ValidationError:
        raise HTTPException(422, "回调格式不正确") from None
    with db(write=True) as conn:
        settle(conn, event.order_id, "hook_" + event.event_id, event.amount)
    return {"ok": True}
