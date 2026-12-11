"""Create an engineer account for the console.

Usage::

    python -m src.governance.create_user --username mmekni --name "Meriam Mekni"

The password is asked for twice and never echoed.
"""

from __future__ import annotations

import argparse
import getpass
import sys

from src.governance.store import DEFAULT_DB_PATH, GovernanceStore


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--username", required=True)
    p.add_argument("--name", required=True, help="display name shown in the console and on work orders")
    p.add_argument("--db", default=str(DEFAULT_DB_PATH))
    args = p.parse_args(argv)
    password = getpass.getpass("Password: ")
    if password != getpass.getpass("Repeat password: "):
        print("Passwords do not match.", file=sys.stderr)
        return 1
    try:
        user = GovernanceStore(args.db).create_user(args.username, args.name, password)
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"Created engineer account {user.username!r} ({user.display_name}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
