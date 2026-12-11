"""Demo engineer account, created when the governance database has no users yet.

Local demo only: the console binds to 127.0.0.1 by default. For any shared
deployment, create real accounts with ``python -m src.governance.create_user``
before the first start, so this account is never created.
"""

from __future__ import annotations

import logging

from src.governance.store import GovernanceStore

logger = logging.getLogger(__name__)

DEMO_USERNAME = "engineer"
DEMO_DISPLAY_NAME = "Meriam Mekni"
DEMO_PASSWORD = "energymind-demo"


def ensure_demo_user(store: GovernanceStore) -> bool:
    """Creates the demo account if there are no accounts; returns True if it did."""
    if store.user_count():
        return False
    store.create_user(DEMO_USERNAME, DEMO_DISPLAY_NAME, DEMO_PASSWORD)
    logger.warning("No engineer accounts found: created the demo account %r (password in src/governance/seed.py).",
                   DEMO_USERNAME)
    return True
