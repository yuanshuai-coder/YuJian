import argparse
from getpass import getpass
import logging
import re
from time import sleep

from .core.security import hasher
from .demo import seed
from .infrastructure.database import engine, one, run
from .jobs.reminders import send_reminders
from .repositories.audit import audit


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create-staff")
    create.add_argument("--phone", required=True)
    create.add_argument("--role", choices=["operator", "admin"], required=True)
    commands.add_parser("seed-demo")
    reminder = commands.add_parser("send-reminders")
    reminder.add_argument("--watch", action="store_true")
    args = parser.parse_args()
    if args.command == "send-reminders":
        if not args.watch:
            send_reminders()
            return
        while True:
            try:
                send_reminders()
            except Exception:
                logging.exception("预约提醒任务执行失败")
            sleep(60)
    if args.command == "create-staff" and not re.fullmatch(r"1[0-9]{10}", args.phone):
        parser.error("手机号必须是 11 位数字")
    password = getpass("输入密码：")
    if not 12 <= len(password) <= 128 or getpass("确认密码：") != password:
        parser.error("密码至少 12 位，且两次输入必须一致")
    if args.command == "seed-demo":
        try:
            print(seed(password))
        except ValueError as exc:
            parser.error(str(exc))
        return
    with engine().begin() as db:
        if one(db, "SELECT user_id FROM sys_user WHERE phone=:phone", phone=args.phone):
            parser.error("手机号已注册")
        uid = run(db, """INSERT INTO sys_user(phone,password_hash,role_code) VALUES (:phone,:hash,:role)""",
                  phone=args.phone, hash=hasher.hash(password), role=args.role).lastrowid
        audit(db, None, "provision_staff", "user", uid, after={"role": args.role})
    print(f"账号 {uid} 已创建")


if __name__ == "__main__":
    main()
