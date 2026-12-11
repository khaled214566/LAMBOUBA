"""Engineer validation of AI diagnoses and technician work orders.

Everything here lives in its own SQLite file (``data/governance.db``) so it never
touches the telemetry database: engineer accounts and sessions, one ``incidents``
row per episode (the AI verdict and the case status), the engineer's decisions and
the issued work orders, all linked by foreign keys for traceability.
"""
