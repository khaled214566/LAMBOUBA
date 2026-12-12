"""Demo accounts: an engineer, created when the database has no users yet, and an
administrator, created when the database has no administrator yet.

Local demo only: the console binds to 127.0.0.1 by default. For any shared
deployment, create real accounts before the first start, so neither is created::

    python -m src.governance.create_user --username jdoe --full-name "Jane Doe" --role admin
"""

from __future__ import annotations

import logging

from src.governance.store import GovernanceStore

logger = logging.getLogger(__name__)

DEMO_USERNAME = "engineer"
DEMO_PASSWORD = "energymind-demo"
DEMO_FULL_NAME = "Demo Engineer"
DEMO_ADMIN_USERNAME = "admin"
DEMO_ADMIN_PASSWORD = "energymind-admin"
DEMO_ADMIN_FULL_NAME = "Demo Administrator"


def ensure_demo_user(store: GovernanceStore) -> bool:
    """Creates the demo account if there are no accounts; returns True if it did.

    A demo account created before full names existed gets its full name here.
    """
    if store.user_count():
        store.set_full_name(DEMO_USERNAME, DEMO_FULL_NAME, only_if_empty=True)
        return False
    store.create_user(DEMO_USERNAME, DEMO_PASSWORD, DEMO_FULL_NAME)
    logger.warning("No engineer accounts found: created the demo account %r (password in src/governance/seed.py).",
                   DEMO_USERNAME)
    return True


def ensure_demo_admin(store: GovernanceStore) -> bool:
    """Creates the demo administrator if no administrator exists; returns True if it did."""
    if store.admin_count():
        return False
    store.create_user(DEMO_ADMIN_USERNAME, DEMO_ADMIN_PASSWORD, DEMO_ADMIN_FULL_NAME, role="admin")
    logger.warning("No administrator found: created the demo administrator %r (password in src/governance/seed.py).",
                   DEMO_ADMIN_USERNAME)
    return True
