"""Provision Member 3's read-only MySQL user from `.env` (no hardcoded secrets).

Creates `DB_READONLY_USER` with SELECT-only grants on the four core tables
and `vw_transaction_investigation`. Never prints or logs the password.
"""

from __future__ import annotations

from config import DB_NAME, DB_READONLY_PASSWORD, DB_READONLY_USER
from db_connection import get_mysql_connection

ALLOWED_OBJECTS = [
    "Customers",
    "Branches",
    "Accounts",
    "Transactions",
    "vw_transaction_investigation",
]


def main() -> None:
    if not DB_READONLY_PASSWORD or "your_readonly_password" in DB_READONLY_PASSWORD:
        raise ValueError(
            "Set a strong DB_READONLY_PASSWORD in .env before running setup_readonly_user.py."
        )

    conn = get_mysql_connection(include_database=True)
    cursor = conn.cursor()
    try:
        for host in ("localhost", "127.0.0.1"):
            cursor.execute(
                f"CREATE USER IF NOT EXISTS %s@%s IDENTIFIED BY %s",
                (DB_READONLY_USER, host, DB_READONLY_PASSWORD),
            )
            cursor.execute(
                f"ALTER USER %s@%s IDENTIFIED BY %s",
                (DB_READONLY_USER, host, DB_READONLY_PASSWORD),
            )
            for obj in ALLOWED_OBJECTS:
                cursor.execute(
                    f"GRANT SELECT ON `{DB_NAME}`.`{obj}` TO %s@%s",
                    (DB_READONLY_USER, host),
                )
        cursor.execute("FLUSH PRIVILEGES")
        conn.commit()
        cursor.execute("SHOW GRANTS FOR %s@%s", (DB_READONLY_USER, "localhost"))
        grants = [row[0] for row in cursor.fetchall()]
        print(f"Provisioned read-only user '{DB_READONLY_USER}' on localhost and 127.0.0.1.")
        for g in grants:
            print("  GRANT:", g)
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    main()
