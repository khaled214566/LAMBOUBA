"""Create an engineer account for the console.

Usage::

    python -m src.governance.create_user --username jdoe --full-name "Jane Doe" [--role admin]

The full name is what the decision log shows for this engineer, so give each person their own
account. It is asked for when --full-name is left out. The password is asked for twice and never echoed.

To set the full name of an account that already exists::

    python -m src.governance.create_user --username jdoe --full-name "Jane Doe" --set-name
"""

from __future__ import annotations

import argparse
import getpass
import sys

from src.governance.store import DEFAULT_DB_PATH, ROLES, GovernanceStore


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--username", required=True)
    p.add_argument("--full-name", help="the engineer's full name, shown in the decision log")
    p.add_argument("--role", choices=ROLES, default="engineer",
                   help="admin accounts can also create accounts in the console (default: engineer)")
    p.add_argument("--set-name", action="store_true",
                   help="only set the full name of an existing account (no password asked)")
    p.add_argument("--db", default=str(DEFAULT_DB_PATH))
    args = p.parse_args(argv)
    full_name = (args.full_name or "").strip() or input("Full name: ").strip()
    if not full_name:
        print("A full name is required: the decision log names who made each decision.", file=sys.stderr)
        return 1
    if args.set_name:
        if not GovernanceStore(args.db).set_full_name(args.username, full_name):
            print(f"No engineer account {args.username!r}.", file=sys.stderr)
            return 1
        print(f"Full name of {args.username!r} set to {full_name!r}.")
        return 0
    password = getpass.getpass("Password: ")
    if password != getpass.getpass("Repeat password: "):
        print("Passwords do not match.", file=sys.stderr)
        return 1
    try:
        user = GovernanceStore(args.db).create_user(args.username, password, full_name, role=args.role)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"Created {user.role} account {user.username!r} ({user.full_name}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
