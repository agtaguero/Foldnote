"""Offline, single-use entitlements. Only a new batch returns the original codes."""
import csv
import io
import re
import secrets
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import Field

from .auth import Payload, authorized, digest, limit
from .billing import expire
from .storage import DAY, activate_pro, now, refresh, user_view

router = APIRouter(prefix="/api")
ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
BAD_CODE = "兑换码无效、已失效或已被使用"
BATCH_SIZE = 10


class Batch(Payload):
    request_id: str = Field(pattern=r"^[A-Za-z0-9_-]{16,80}$")
    label: str = Field(default="", max_length=40, pattern=r"^[\p{L}\p{N} _-]*$")
    kind: Literal["credits", "pro"]
    amount: int = Field(default=1, ge=1, le=1000)
    quantity: int = Field(ge=1, le=100)
    valid_days: int = Field(ge=1, le=365)


class Exchange(Payload):
    code: str = Field(min_length=1, max_length=100)


def normalized(code):
    return re.sub(r"[\s-]+", "", code).upper()


def code_digest(code):
    return digest("voucher-v1:" + normalized(code))


def new_code():
    return "FN-" + "-".join("".join(secrets.choice(ALPHABET) for _ in range(5)) for _ in range(6))


def batch_view(row):
    return {k: row[k] for k in ("id", "label", "creator", "created", "expires", "kind", "amount", "quantity")}


def ticket_view(row, stamp):
    status = ("used" if row["redeemed_at"] is not None else "revoked" if row["revoked_at"] is not None
              else "expired" if row["expires"] <= stamp else "ready")
    return {"id": row["id"], "mask": "FN-•••••-" + row["suffix"], "status": status,
            "kind": row["kind"], "amount": row["amount"], "expires": row["expires"],
            "redeemed_at": row["redeemed_at"]}


def audit(conn, uid, action, quantity, stamp):
    conn.execute("INSERT INTO audit(actor,target,action,value,created) VALUES(?,?,?,?,?)",
                 (uid, uid, action, quantity, stamp))


@router.post("/admin/voucher-batches")
def issue(body: Batch, request: Request):
    if body.kind == "pro" and body.amount != 1:
        raise HTTPException(422, "每张专业版兑换码仅发放一期")
    with authorized(request, admin=True) as (conn, user):
        uid = user["id"]
        existing = conn.execute("SELECT * FROM voucher_batches WHERE creator=? AND request_id=?",
                                (uid, body.request_id)).fetchone()
        if existing:
            if (existing["label"] != body.label.strip() or existing["kind"] != body.kind
                    or existing["quantity"] != body.quantity or existing["amount"] != body.amount
                    or existing["expires"]-existing["created"] != body.valid_days*DAY):
                raise HTTPException(409, "该请求编号已用于其他批次")
            return {"batch": batch_view(existing), "replayed": True, "codes": []}
        stamp = now()
        batch_id = secrets.token_hex(10)
        conn.execute("""INSERT INTO voucher_batches(id,request_id,creator,label,created,expires,
                     kind,amount,quantity) VALUES (?,?,?,?,?,?,?,?,?)""",
                     (batch_id, body.request_id, uid, body.label.strip(), stamp,
                      stamp + body.valid_days * DAY, body.kind, body.amount, body.quantity))
        codes = []
        for _ in range(body.quantity):
            code = new_code()
            reference = secrets.token_hex(12)
            conn.execute("INSERT INTO vouchers(id,batch_id,code_digest,suffix) VALUES(?,?,?,?)",
                         (reference, batch_id, code_digest(code), code[-5:]))
            codes.append({"id": reference, "code": code})
        audit(conn, uid, "voucher:issue", len(codes), stamp)
        batch = conn.execute("SELECT * FROM voucher_batches WHERE id=?", (batch_id,)).fetchone()
        return {"batch": batch_view(batch), "replayed": False, "codes": codes}


@router.get("/admin/voucher-batches")
def list_batches(request: Request, page: int = Query(1, ge=1, le=1000000),
                 search: str = Query("", max_length=40)):
    with authorized(request, admin=True) as (conn, _):
        stamp = now()
        stats = conn.execute("""
            SELECT COUNT(*) AS issued, COUNT(redeemed_at) AS used, COUNT(revoked_at) AS revoked,
                   COUNT(CASE WHEN expires<=? AND redeemed_at IS NULL AND revoked_at IS NULL THEN 1 END)
                   AS expired FROM vouchers JOIN voucher_batches b ON batch_id=b.id""", (stamp,)).fetchone()
        q = search.strip().lower()
        where = "WHERE instr(lower(b.label),?)>0 OR instr(b.id,?)>0"
        count = conn.execute(f"SELECT COUNT(*) FROM voucher_batches b {where}", (q, q)).fetchone()[0]
        rows = conn.execute(f"""SELECT b.*, COUNT(v.redeemed_at) AS used,COUNT(v.revoked_at) AS revoked
              FROM voucher_batches b JOIN vouchers v ON v.batch_id=b.id {where}
              GROUP BY b.id ORDER BY b.rowid DESC LIMIT ? OFFSET ?""",
                            (q, q, BATCH_SIZE, (page-1)*BATCH_SIZE))
        items = []
        for row in rows:
            remaining = row["quantity"] - row["used"] - row["revoked"]
            items.append(dict(batch_view(row), used=row["used"], revoked=row["revoked"],
                              ready=remaining if row["expires"] > stamp else 0,
                              expired=remaining if row["expires"] <= stamp else 0))
        return {"counts": dict(stats), "items": items, "total": count, "page_size": BATCH_SIZE}


def batch_details(conn, batch_id):
    batch = conn.execute("SELECT * FROM voucher_batches WHERE id=?", (batch_id,)).fetchone()
    if not batch:
        raise HTTPException(404, "未找到该批次")
    stamp = now()
    rows = conn.execute("""SELECT v.*, b.kind, b.amount, b.expires FROM vouchers v
             JOIN voucher_batches b ON v.batch_id=b.id WHERE b.id=? ORDER BY v.rowid""", (batch_id,))
    # Internal numeric references suffice for reconciling a redemption. No email or raw code.
    items = [dict(ticket_view(row, stamp), redeemed_by=row["redeemed_by"],
                  revoked_by=row["revoked_by"], revoked_at=row["revoked_at"]) for row in rows]
    return {"batch": batch_view(batch), "items": items}


@router.get("/admin/voucher-batches/{batch_id}")
def details(batch_id: str, request: Request):
    with authorized(request, admin=True) as (conn, _):
        return batch_details(conn, batch_id)


def utc(stamp):
    return datetime.fromtimestamp(stamp, timezone.utc).isoformat(timespec="seconds") if stamp else ""


@router.get("/admin/voucher-batches/{batch_id}/report.csv")
def report(batch_id: str, request: Request):
    with authorized(request, admin=True) as (conn, _):
        info = batch_details(conn, batch_id)
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["批次编号", "兑换记录编号", "兑换码尾号", "权益", "数量", "状态",
                     "有效期止(UTC)", "兑换用户编号", "兑换时间(UTC)", "撤销人编号", "撤销时间(UTC)"])
    status = {"used":"已兑换", "expired":"已过期", "ready":"可用", "revoked":"已撤销"}
    # Omit all user-entered strings so spreadsheet programs never evaluate formulas.
    for item in info["items"]:
        writer.writerow(["B-"+batch_id, "V-"+item["id"], item["mask"], "专业版" if item["kind"]=="pro" else "额度",
                         item["amount"], status[item["status"]], utc(item["expires"]), item["redeemed_by"],
                         utc(item["redeemed_at"]), item["revoked_by"], utc(item["revoked_at"])])
    return Response("\ufeff" + output.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="report-{batch_id}.csv"'})


@router.post("/admin/voucher-batches/{batch_id}/revoke")
def revoke_batch(batch_id: str, request: Request):
    with authorized(request, admin=True) as (conn, user):
        row = conn.execute("SELECT expires FROM voucher_batches WHERE id=?", (batch_id,)).fetchone()
        if not row:
            raise HTTPException(404, "未找到该批次")
        stamp = now()
        changed = conn.execute("""UPDATE vouchers SET revoked_by=?,revoked_at=? WHERE batch_id=?
                               AND revoked_at IS NULL AND redeemed_at IS NULL AND ?>?""",
                               (user["id"], stamp, batch_id, row["expires"], stamp)).rowcount
        if changed:
            audit(conn, user["id"], "voucher:revoke", changed, stamp)
        return {"revoked": changed}


@router.post("/admin/vouchers/{ticket_id}/revoke")
def revoke(ticket_id: str, request: Request):
    with authorized(request, admin=True) as (conn, user):
        row = conn.execute("""SELECT v.*,b.expires FROM vouchers v
                           JOIN voucher_batches b ON v.batch_id=b.id WHERE v.id=?""", (ticket_id,)).fetchone()
        if not row:
            raise HTTPException(404, "未找到该兑换码")
        if row["revoked_at"] is not None:
            return {"revoked": 0}
        stamp = now()
        if row["redeemed_at"] is not None or row["expires"] <= stamp:
            raise HTTPException(409, "已兑换或过期，无法撤销")
        conn.execute("UPDATE vouchers SET revoked_by=?,revoked_at=? WHERE id=?", (user["id"], stamp, ticket_id))
        audit(conn, user["id"], "voucher:revoke", 1, stamp)
        return {"revoked": 1}


def exchange(request, code, *, commit):
    with authorized(request) as (_, user):
        uid = user["id"]
    limit(f"exchange:{uid}", 20, 60)
    with authorized(request) as (conn, user):
        stamp = now()
        row = conn.execute("""SELECT v.*,b.kind,b.amount,b.expires FROM vouchers v
             JOIN voucher_batches b ON v.batch_id=b.id WHERE v.code_digest=?""", (code_digest(code),)).fetchone()
        if row and row["redeemed_by"] == uid:
            return {"record": ticket_view(row, stamp), "user": user_view(user), "replayed": True}
        if not row or row["revoked_at"] is not None or row["redeemed_at"] is not None or row["expires"]<=stamp:
            raise HTTPException(409, BAD_CODE)
        if row["kind"]=="pro" and user["plan"]=="pro":
            raise HTTPException(409, "专业版已生效，此码未消耗。请在本期结束且兑换码仍有效时使用。")
        if not commit:
            return {"record": ticket_view(row, stamp), "user": user_view(user), "replayed": False}
        # BEGIN IMMEDIATE serializes this with other users, revocations, and order confirmations.
        changed = conn.execute("""UPDATE vouchers SET redeemed_by=?,redeemed_at=? WHERE id=?
                    AND redeemed_at IS NULL AND revoked_at IS NULL""", (uid, stamp, row["id"])).rowcount
        if changed != 1:
            raise HTTPException(409, BAD_CODE)
        if row["kind"] == "pro":
            expire(conn)
            activate_pro(conn, uid, stamp)
        else:
            conn.execute("UPDATE users SET bonus=bonus+? WHERE id=?", (row["amount"], uid))
        record = dict(ticket_view(row, stamp), status="used", redeemed_at=stamp)
        return {"record": record, "user": user_view(refresh(conn, uid)), "replayed": False}


@router.post("/billing/vouchers/preview")
def preview(body: Exchange, request: Request):
    return exchange(request, body.code, commit=False)


@router.post("/billing/vouchers/redeem")
def redeem(body: Exchange, request: Request):
    return exchange(request, body.code, commit=True)


@router.get("/billing/redemptions")
def redemptions(request: Request):
    with authorized(request) as (conn, user):
        stamp = now()
        rows = conn.execute("""SELECT v.*,b.kind,b.amount,b.expires FROM vouchers v
                     JOIN voucher_batches b ON v.batch_id=b.id WHERE redeemed_by=?
                     ORDER BY redeemed_at DESC, v.rowid DESC LIMIT 50""", (user["id"],))
        return [ticket_view(row, stamp) for row in rows]
