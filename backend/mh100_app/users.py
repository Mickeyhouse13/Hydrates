"""Manage individual accounts: `python -m mh100_app.users add alice --role operator`.

Run it on the machine that holds the data directory (MH100_DATA_DIR, default lab_data at the repository root). The password is read from the
terminal, or from the MH100_NEW_PASSWORD environment variable for scripted set-up; it is never taken as a command-line argument.
Once at least one account exists the dashboard asks people to sign in, and the shared MH100_API_KEY becomes read-only.
"""
from __future__ import annotations

import argparse
import getpass
import os
import re
import sys

from . import data_home, security
from .storage import Storage

NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,39}$")


def add_user(st: Storage, username: str, role: str, password: str) -> None:
    if not NAME.match(username):
        raise ValueError("username: 2-40 letters, digits, '.', '_' or '-', starting with a letter or digit")
    if role not in ("viewer", "operator"):
        raise ValueError("role must be viewer or operator")
    if len(password) < security.MIN_PASSWORD_LENGTH:
        raise ValueError(f"password must be at least {security.MIN_PASSWORD_LENGTH} characters")
    st.upsert_user(username, role, security.hash_password(password))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="mh100_app.users", description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add", help="create a user, or change an existing user's role and password")
    a.add_argument("username")
    a.add_argument("--role", choices=("viewer", "operator"), required=True)
    sub.add_parser("list", help="list users")
    d = sub.add_parser("disable", help="disable a user (their sessions stop working immediately)")
    d.add_argument("username")
    args = ap.parse_args(argv)
    st = Storage(data_home.data_dir())
    if args.cmd == "list":
        for u in st.list_users():
            print(f"{u['username']}\t{u['role']}\t{'disabled' if u['disabled'] else 'active'}")
        return 0
    if args.cmd == "disable":
        print("disabled" if st.disable_user(args.username) else "no such user")
        return 0
    pw = os.environ.get("MH100_NEW_PASSWORD") or getpass.getpass("Password: ")
    try:
        add_user(st, args.username, args.role, pw)
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    print(f"saved {args.username} ({args.role})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
