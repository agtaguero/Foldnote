"""Admin views intentionally exclude meeting titles, transcripts and generated output."""
from typing import Literal
from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import Field

from .auth import Payload, authorized
from .storage import DAY, now, refresh, user_view

router = APIRouter(prefix="/api/admin")


class Action(Payload):
    action: Literal["grant", "disable", "enable"]
    amount: int = Field(default=0, ge=0, le=1000)


@router.get("/summary")
def summary(request: Request, page: int = Query(default=1, ge=1, le=1000000),
            search: str = Query(default="", max_length=254)):
    with authorized(request, admin=True) as (conn, _):
        stamp = now()
        counts = conn.execute("""
          SELECT COUNT(*) AS accounts, COALESCE(SUM(disabled),0) AS disabled,
            COUNT(CASE WHEN plan='pro' AND period_end>? THEN 1 END) AS pro,
            (SELECT COUNT(*) FROM jobs WHERE status IN ('done','deleted')) AS jobs,
            (SELECT COUNT(*) FROM orders WHERE status='paid') AS paid,
            (SELECT COALESCE(SUM(amount),0) FROM orders WHERE status='paid') AS cents
          FROM users""", (stamp,)).fetchone()
        today = stamp - stamp % DAY
        daily = []
        for d in range(6, -1, -1):
            start = today - d * DAY
            new_jobs = conn.execute("""SELECT COUNT(*) FROM jobs WHERE status IN ('done','deleted')
                                   AND created >= ? AND created < ?""", (start, start+DAY)).fetchone()[0]
            daily.append({"date": start, "jobs": new_jobs})
        q = search.strip().lower()
        total = conn.execute("SELECT COUNT(*) FROM users WHERE instr(email,?)>0", (q,)).fetchone()[0]
        rows = conn.execute("""SELECT id FROM users WHERE instr(email,?)>0
                         ORDER BY id DESC LIMIT 20 OFFSET ?""", (q, (page-1)*20)).fetchall()
        audit = [dict(row) for row in conn.execute("""
            SELECT a.action,a.value,a.created,t.email AS target,u.email AS actor
            FROM audit a JOIN users t ON t.id=a.target LEFT JOIN users u ON u.id=a.actor
            ORDER BY a.id DESC LIMIT 10""")]
        return {"counts": dict(counts), "daily": daily, "total": total, "audit": audit,
                "items": [user_view(refresh(conn, row["id"])) for row in rows]}


@router.post("/users/{uid}")
def update(uid: int, body: Action, request: Request):
    with authorized(request, admin=True) as (conn, admin):
        target = refresh(conn, uid)
        if not target:
            raise HTTPException(404, "未找到用户")
        if target["role"] == "admin":
            raise HTTPException(403, "请使用命令行管理管理员账号")
        if body.action == "grant":
            if not body.amount:
                raise HTTPException(422, "一次可赠送 1 至 1000 次")
            conn.execute("UPDATE users SET bonus=bonus+? WHERE id=?", (body.amount, uid))
        else:
            disabled = int(body.action == "disable")
            conn.execute("UPDATE users SET disabled=? WHERE id=?", (disabled, uid))
            if disabled:
                conn.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
        conn.execute("INSERT INTO audit(actor,target,action,value,created) VALUES(?,?,?,?,?)",
                     (admin["id"], uid, body.action, body.amount if body.action=="grant" else None, now()))
        return user_view(refresh(conn, uid))
