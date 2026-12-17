"""Grant or revoke admin privileges only for an existing, trusted user."""
import argparse
from kit.storage import db, init, now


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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="设置现有用户角色，变更后需重新登录")
    parser.add_argument("role", choices=("admin", "user"))
    parser.add_argument("email")
    args = parser.parse_args()
    set_role(args.email, args.role)
    print("角色已更新，请重新登录。")
