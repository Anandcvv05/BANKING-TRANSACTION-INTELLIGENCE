"""Database verification & Member 3 integration check script.

Verifies:
1. Core tables, staging/audit tables, and integration view exist.
2. Primary keys are defined on all four core tables.
3. Foreign key relationships are enforced and zero orphan rows exist.
4. Duplicate transaction_id inserts are rejected (tested inside a rolled-back transaction).
5. CHECK constraints reject invalid enum values (tested inside a rolled-back transaction).
6. Record counts match cleaned CSV source files (accounting for documented rejections).
7. All 15 SQL investigation queries execute without error.
8. Member 3 view `vw_transaction_investigation` returns all required columns & consistent formats.
9. Optional read-only user verification (SELECT works, write denied) when configured in `.env`.
"""

from __future__ import annotations

import csv
import json
from datetime import datetime, timezone

from mysql.connector import Error as MySQLError

from config import (
    DATASETS_CLEANED_DIR,
    DB_NAME,
    DB_READONLY_PASSWORD,
    DB_READONLY_USER,
    INVESTIGATION_QUERIES_SQL,
    REPORTS_DIR,
    ensure_output_dirs,
)
from db_connection import get_mysql_connection
from execute_queries import parse_investigation_queries

REQUIRED_TABLES = ["Customers", "Branches", "Accounts", "Transactions"]
SUPPORT_TABLES = ["load_rejected_records", "load_audit_log"]
REQUIRED_VIEWS = ["vw_transaction_investigation"]
REQUIRED_VIEW_COLUMNS = [
    "transaction_id",
    "account_id",
    "transaction_date",
    "transaction_time",
    "transaction_type",
    "transaction_amount",
    "transaction_mode",
    "transaction_location",
    "transaction_status",
    "account_status",
    "customer_id",
    "branch_name",
]


def _csv_row_count(filename: str) -> int:
    path = DATASETS_CLEANED_DIR / filename
    with path.open("r", encoding="utf-8", newline="") as fh:
        return sum(1 for _ in csv.DictReader(fh))


def _record_check(checks: list[dict], name: str, passed: bool, details: str) -> None:
    status = "PASS" if passed else "FAIL"
    checks.append({"check": name, "status": status, "details": details})
    print(f"[{status}] {name}: {details}")


def main() -> None:
    ensure_output_dirs()
    checks: list[dict] = []

    conn = get_mysql_connection(include_database=True)
    cursor = conn.cursor()
    try:
        # 1. Server & connection check
        cursor.execute("SELECT VERSION(), DATABASE(), CURRENT_USER()")
        mysql_ver, db_name, cur_user = cursor.fetchone()
        _record_check(
            checks, "Database Connection",
            (db_name or "").lower() == DB_NAME.lower(),
            f"Connected to {db_name} on MySQL {mysql_ver} as {cur_user}",
        )

        # 2. Tables & View exist
        cursor.execute(
            """
            SELECT TABLE_NAME, TABLE_TYPE
            FROM information_schema.TABLES
            WHERE TABLE_SCHEMA = %s
            """,
            (DB_NAME,),
        )
        objects = {name.lower(): ttype for name, ttype in cursor.fetchall()}
        missing_core = [t for t in REQUIRED_TABLES if objects.get(t.lower()) != "BASE TABLE"]
        missing_support = [t for t in SUPPORT_TABLES if objects.get(t.lower()) != "BASE TABLE"]
        missing_views = [v for v in REQUIRED_VIEWS if objects.get(v.lower()) != "VIEW"]
        _record_check(
            checks, "Core & Support Tables Exist",
            not missing_core and not missing_support,
            f"Core OK={REQUIRED_TABLES}, Support OK={SUPPORT_TABLES}"
            if not missing_core and not missing_support
            else f"Missing core={missing_core}, support={missing_support}",
        )
        _record_check(
            checks, "Integration View Exists",
            not missing_views,
            "vw_transaction_investigation present" if not missing_views else f"Missing={missing_views}",
        )

        # 3. Primary Keys
        cursor.execute(
            """
            SELECT TABLE_NAME, COLUMN_NAME
            FROM information_schema.KEY_COLUMN_USAGE
            WHERE TABLE_SCHEMA = %s AND CONSTRAINT_NAME = 'PRIMARY'
            """,
            (DB_NAME,),
        )
        pks = {tbl.lower(): col.lower() for tbl, col in cursor.fetchall()}
        expected_pks = {
            "Customers": "customer_id",
            "Branches": "branch_id",
            "Accounts": "account_id",
            "Transactions": "transaction_id",
        }
        pk_ok = all(pks.get(tbl.lower()) == col.lower() for tbl, col in expected_pks.items())
        _record_check(checks, "Primary Keys Configured", pk_ok, f"Detected PKs: {pks}")

        # 4. Foreign Keys + Orphan check
        cursor.execute(
            """
            SELECT TABLE_NAME, COLUMN_NAME, REFERENCED_TABLE_NAME, REFERENCED_COLUMN_NAME
            FROM information_schema.KEY_COLUMN_USAGE
            WHERE TABLE_SCHEMA = %s AND REFERENCED_TABLE_NAME IS NOT NULL
            ORDER BY TABLE_NAME, COLUMN_NAME
            """,
            (DB_NAME,),
        )
        fks = cursor.fetchall()
        fk_desc = [f"{t}.{c}->{rt}.{rc}" for t, c, rt, rc in fks]
        cursor.execute("SELECT COUNT(*) FROM Accounts a LEFT JOIN Customers c ON a.customer_id = c.customer_id WHERE c.customer_id IS NULL")
        o1 = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM Accounts a LEFT JOIN Branches b ON a.branch_name = b.branch_name WHERE b.branch_name IS NULL")
        o2 = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM Transactions t LEFT JOIN Accounts a ON t.account_id = a.account_id WHERE a.account_id IS NULL")
        o3 = cursor.fetchone()[0]
        fk_ok = len(fks) >= 3 and (o1 + o2 + o3) == 0
        _record_check(
            checks, "Foreign Keys & Zero Orphans",
            fk_ok,
            f"FKs={fk_desc}; orphans(acc->cust={o1}, acc->br={o2}, txn->acc={o3})",
        )

        # 5. CHECK Constraints metadata
        cursor.execute(
            """
            SELECT tc.TABLE_NAME, cc.CONSTRAINT_NAME, cc.CHECK_CLAUSE
            FROM information_schema.TABLE_CONSTRAINTS tc
            JOIN information_schema.CHECK_CONSTRAINTS cc
              ON tc.CONSTRAINT_SCHEMA = cc.CONSTRAINT_SCHEMA
             AND tc.CONSTRAINT_NAME = cc.CONSTRAINT_NAME
            WHERE tc.TABLE_SCHEMA = %s AND tc.CONSTRAINT_TYPE = 'CHECK'
            ORDER BY tc.TABLE_NAME, cc.CONSTRAINT_NAME
            """,
            (DB_NAME,),
        )
        chk_rows = cursor.fetchall()
        _record_check(
            checks, "CHECK Constraints Defined",
            len(chk_rows) >= 4,
            f"{len(chk_rows)} CHECK constraints: {[r[1] for r in chk_rows]}",
        )

        # 6. Duplicate transaction_id enforcement test (rolled back)
        cursor.execute("SELECT transaction_id, account_id, transaction_date, transaction_time, transaction_type, transaction_amount, transaction_mode, transaction_status FROM Transactions LIMIT 1")
        sample_txn = cursor.fetchone()
        dup_blocked = False
        if sample_txn:
            try:
                cursor.execute(
                    """
                    INSERT INTO Transactions
                        (transaction_id, account_id, transaction_date, transaction_time,
                         transaction_type, transaction_amount, transaction_mode, transaction_status)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    sample_txn,
                )
                conn.rollback()
            except MySQLError as exc:
                conn.rollback()
                dup_blocked = exc.errno == 1062
        _record_check(
            checks, "Duplicate transaction_id Blocked",
            dup_blocked,
            f"PK rejected duplicate insert for {sample_txn[0]}" if dup_blocked else "Duplicate insert was NOT blocked!",
        )

        # 7. Record count reconciliation vs source cleaned CSVs
        mapping = [
            ("customers", "cleaned_customers.csv", "Customers"),
            ("branches", "cleaned_branches.csv", "Branches"),
            ("accounts", "cleaned_accounts.csv", "Accounts"),
            ("transactions", "cleaned_transactions.csv", "Transactions"),
        ]
        reconciled = True
        count_details = []
        for ds_name, fname, tbl in mapping:
            src_cnt = _csv_row_count(fname)
            cursor.execute(f"SELECT COUNT(*) FROM `{tbl}`")
            db_cnt = cursor.fetchone()[0]
            cursor.execute(
                "SELECT COUNT(*) FROM `load_rejected_records` WHERE dataset_name = %s",
                (ds_name,),
            )
            rej_cnt = cursor.fetchone()[0]
            # Check latest run rejection count if multiple runs occurred
            ok = (db_cnt + rej_cnt) >= src_cnt and db_cnt <= src_cnt
            if not ok:
                reconciled = False
            count_details.append(f"{tbl}: db={db_cnt}, csv={src_cnt}, rej_log={rej_cnt}")
        _record_check(
            checks, "Record Count Reconciliation",
            reconciled,
            "; ".join(count_details),
        )

        # 8. Investigation Queries Q01-Q15 execution check
        queries = parse_investigation_queries(INVESTIGATION_QUERIES_SQL)
        q_ok = True
        q_errors = []
        for qid, _, sql in queries:
            try:
                cursor.execute(sql)
                _ = cursor.fetchall()
            except MySQLError as exc:
                q_ok = False
                q_errors.append(f"{qid}: {exc.msg}")
        _record_check(
            checks, "SQL Investigation Queries (Q01-Q15)",
            q_ok and len(queries) == 15,
            f"All {len(queries)} queries executed successfully" if q_ok else f"Errors: {q_errors}",
        )

        # 9. Member 3 Integration View Verification
        cursor.execute(
            """
            SELECT COLUMN_NAME
            FROM information_schema.COLUMNS
            WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'vw_transaction_investigation'
            """,
            (DB_NAME,),
        )
        view_cols = [r[0] for r in cursor.fetchall()]
        missing_vcols = [c for c in REQUIRED_VIEW_COLUMNS if c not in view_cols]
        cursor.execute("SELECT COUNT(*) FROM Transactions")
        txn_total = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*), SUM(CASE WHEN account_status IS NULL THEN 1 ELSE 0 END) FROM vw_transaction_investigation")
        view_total, null_acc_status = cursor.fetchone()
        view_ok = (not missing_vcols) and (view_total == txn_total) and (null_acc_status == 0)
        _record_check(
            checks, "Member 3 Integration View Verification",
            view_ok,
            f"rows={view_total}/{txn_total}, null_account_status={null_acc_status}, missing_cols={missing_vcols}",
        )

        # 10. Verify invalid ENUM/CHECK rejected (rolled back)
        chk_blocked = False
        if sample_txn:
            bad_txn = ("TXN_CHK_TEST_000", sample_txn[1], sample_txn[2], sample_txn[3],
                       "INVALID_TYPE", sample_txn[5], sample_txn[6], sample_txn[7])
            try:
                cursor.execute(
                    """
                    INSERT INTO Transactions
                        (transaction_id, account_id, transaction_date, transaction_time,
                         transaction_type, transaction_amount, transaction_mode, transaction_status)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    bad_txn,
                )
                conn.rollback()
            except MySQLError as exc:
                conn.rollback()
                chk_blocked = exc.errno == 3819
        _record_check(
            checks, "CHECK Constraint Enforcement",
            chk_blocked,
            "MySQL rejected invalid transaction_type (errno 3819)" if chk_blocked else "CHECK constraint did NOT block invalid insert!",
        )

    finally:
        cursor.close()
        conn.close()

    # 11. Optional Member 3 read-only user check
    if DB_READONLY_PASSWORD and "your_readonly_password" not in DB_READONLY_PASSWORD:
        ro_conn = None
        try:
            ro_conn = get_mysql_connection(include_database=True, readonly=True)
            ro_cur = ro_conn.cursor()
            ro_cur.execute("SELECT COUNT(*) FROM vw_transaction_investigation")
            ro_cnt = ro_cur.fetchone()[0]
            write_denied = False
            try:
                ro_cur.execute("DELETE FROM Transactions WHERE transaction_id = 'NONEXISTENT_ID'")
                ro_conn.rollback()
            except MySQLError as exc:
                write_denied = exc.errno in (1142, 1143)
            ro_cur.close()
            _record_check(
                checks, "Member 3 Read-Only Access",
                write_denied and ro_cnt >= 0,
                f"User {DB_READONLY_USER} read {ro_cnt} rows from view; DELETE denied={write_denied}",
            )
        except MySQLError as exc:
            _record_check(checks, "Member 3 Read-Only Access", False, f"Read-only test failed: {exc}")
        finally:
            if ro_conn and ro_conn.is_connected():
                ro_conn.close()
    else:
        checks.append({
            "check": "Member 3 Read-Only Access",
            "status": "SKIPPED",
            "details": "DB_READONLY_PASSWORD not configured in .env; run create_readonly_user.sql to provision.",
        })
        print("[SKIPPED] Member 3 Read-Only Access: DB_READONLY_PASSWORD not configured in .env")

    # Export reports
    passed_cnt = sum(1 for c in checks if c["status"] == "PASS")
    failed_cnt = sum(1 for c in checks if c["status"] == "FAIL")
    payload = {
        "verified_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "database": DB_NAME,
        "summary": {"passed": passed_cnt, "failed": failed_cnt, "total": len(checks)},
        "checks": checks,
    }
    json_path = REPORTS_DIR / "database_verification_report.json"
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    md_lines = [
        "# Database Verification Report",
        "",
        f"- **Database:** `{DB_NAME}`",
        f"- **Verified At (UTC):** {payload['verified_at_utc']}",
        f"- **Result:** {passed_cnt} PASSED / {failed_cnt} FAILED ({len(checks)} checks)",
        "",
        "| Check | Status | Details |",
        "| --- | --- | --- |",
    ]
    for c in checks:
        md_lines.append(f"| {c['check']} | {c['status']} | {c['details']} |")
    md_path = REPORTS_DIR / "database_verification_report.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print(f"[REPORT] Exported {json_path.name} and {md_path.name}")

    if failed_cnt > 0:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
