"""Local-only account provisioning, migration and backup. No passwords in argv."""
import argparse
import getpass
import os
from pathlib import Path
import sqlite3

from kit.storage import PERIOD, PLANS, database_path, db, init, now


def set_role(email, role):
    init()
    with db(write=True) as conn:
        row = conn.execute("SELECT id FROM users WHERE email=? AND disabled=0",
                           (email.strip().lower(),)).fetchone()
        if not row:
            raise SystemExit("找不到该账号或账号已停用，请先注册并核实身份。")
        conn.execute("UPDATE users SET role=? WHERE id=?", (role, row[0]))
        conn.execute("DELETE FROM sessions WHERE user_id=?", (row[0],))
        conn.execute("INSERT INTO audit(target, action, created) VALUES(?,?,?)",
                     (row[0], "role:" + role, now()))


def provision(email, action):
    from kit.auth import EMAIL, password_hash
    email = email.strip().lower()
    if len(email) > 254 or not EMAIL.fullmatch(email):
        raise SystemExit("请输入有效邮箱。")
    password = getpass.getpass("设置密码（10 至 128 个字符） ")
    if not 10 <= len(password) <= 128 or not password.strip() or password != getpass.getpass("再次输入密码 "):
        raise SystemExit("密码长度不符、为空或两次输入不同。")
    hashed = password_hash(password)
    init()
    with db(write=True) as conn:
        row = conn.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
        if action == "password":
            if not row:
                raise SystemExit("找不到该账号。")
            uid = row[0]
            conn.execute("UPDATE users SET password=? WHERE id=?", (hashed, uid))
            conn.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
        else:
            if row:
                raise SystemExit("此邮箱已有账号。已停止，未更改原账号。")
            role = "admin" if action == "create-admin" else "user"
            stamp = now()
            uid = conn.execute("""INSERT INTO users(email,password,role,created,period_end,remaining)
                       VALUES(?,?,?,?,?,?)""",
                       (email, hashed, role, stamp, stamp+PERIOD, PLANS["free"]["quota"])).lastrowid
        conn.execute("INSERT INTO audit(target, action, created) VALUES(?,?,?)", (uid, action, now()))


def backup(destination):
    """Use SQLite's online backup API so readers also see committed WAL pages."""
    source = database_path()
    if not source.is_file():
        raise SystemExit("找不到源数据库，请检查 DB_PATH。")
    target = Path(destination)
    try:
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise SystemExit("备份目标已存在。为防止覆盖，请选择新路径。") from None
    os.close(fd)
    src = sqlite3.connect(source.resolve().as_uri()+"?mode=ro", uri=True, timeout=8)
    dst = sqlite3.connect(target)
    try:
        src.backup(dst)
        if dst.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise SystemExit("备份完整性校验未通过，请保留原库并重新备份。")
    finally:
        src.close()
        dst.close()


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description="叠笺本地管理工具，使用与服务相同的 DB_PATH")
    commands = parser.add_subparsers(dest="action", required=True)
    for key, text in (("admin", "提升为管理员"), ("user", "降为普通用户"),
                      ("create-admin", "新建管理员"), ("create-user", "新建用户"),
                      ("password", "重设密码并撤销全部登录")):
        commands.add_parser(key, help=text).add_argument("email")
    commands.add_parser("backup", help="在线备份到新文件").add_argument("destination")
    commands.add_parser("upgrade", help="创建或升级数据库至当前结构")
    args = parser.parse_args()
    if args.action == "upgrade":
        init()
        print("数据库结构已就绪。")
    elif args.action == "backup":
        backup(args.destination)
        print("备份完成，完整性校验通过。请妥善保护备份。")
    elif args.action in ("admin", "user"):
        set_role(args.email, args.action)
        print("角色已更新，请重新登录。")
    else:
        provision(args.email, args.action)
        print("账号已更新，请使用新密码登录。")


if __name__ == "__main__":
    main()
