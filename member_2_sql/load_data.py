"""Reliable, idempotent MySQL data loader for Member 2 (Mission 02).

Features:
- Executes DDL scripts (`create_database.sql` and `create_tables.sql`).
- Loads cleaned CSVs in strict foreign-key dependency order:
    Customers -> Branches -> Accounts -> Transactions
- Validates PK, UNIQUE, FK, NOT NULL, format, and domain CHECK constraints.
- Preserves ALL rejected records in `load_rejected_records` AND exports
  `reports/rejected_records_detail.csv` (never silently deletes records).
- Idempotent restarts: existing records matching primary key are counted as
  `already_loaded_records` / `duplicate_records` rather than failing or duplicating.
- Transactional commit & rollback handling per dataset.
- Writes audit logs to `load_audit_log` and exports
  `reports/database_loading_summary.csv`.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import uuid
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

from mysql.connector import Error as MySQLError

from config import (
    CREATE_DATABASE_SQL,
    CREATE_TABLES_SQL,
    DATASETS_CLEANED_DIR,
    DATASET_LOAD_ORDER,
    REPORTS_DIR,
    ensure_output_dirs,
)
from db_connection import execute_sql_script, get_mysql_connection

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME_RE = re.compile(r"^\d{2}:\d{2}:\d{2}$")

ALLOWED_ACCOUNT_TYPES = {"Savings", "Current"}
ALLOWED_ACCOUNT_STATUS = {"Active", "Inactive", "Blocked"}
ALLOWED_TXN_TYPES = {"Credit", "Debit"}
ALLOWED_TXN_MODES = {"UPI", "ATM", "NEFT", "IMPS", "Card"}
ALLOWED_TXN_STATUS = {"Success", "Failed", "Pending"}


def _clean_str(val: str | None) -> str | None:
    if val is None:
        return None
    stripped = val.strip()
    return stripped if stripped != "" else None


def _parse_date(val: str | None) -> tuple[str | None, str | None]:
    if not val or not DATE_RE.match(val):
        return None, f"Invalid date format: {val!r}"
    try:
        datetime.strptime(val, "%Y-%m-%d")
        return val, None
    except ValueError:
        return None, f"Invalid calendar date: {val!r}"


def _parse_time(val: str | None) -> tuple[str | None, str | None]:
    if not val or not TIME_RE.match(val):
        return None, f"Invalid time format: {val!r}"
    try:
        datetime.strptime(val, "%H:%M:%S")
        return val, None
    except ValueError:
        return None, f"Invalid clock time: {val!r}"


def _parse_decimal(val: str | None) -> tuple[Decimal | None, str | None]:
    if val is None:
        return None, "Missing numeric value"
    try:
        dec = Decimal(val)
        return dec.quantize(Decimal("0.01")), None
    except (InvalidOperation, ValueError):
        return None, f"Invalid decimal amount: {val!r}"


def _fetch_existing_set(cursor, table: str, column: str) -> set[str]:
    cursor.execute(f"SELECT `{column}` FROM `{table}` WHERE `{column}` IS NOT NULL")
    return {row[0] for row in cursor.fetchall()}


def _insert_rejection(cursor, run_id: str, dataset_name: str, row_num: int, record_id: str | None,
                      category: str, reason: str, raw_row: dict, rejected_export: list[dict]) -> None:
    raw_json = json.dumps(raw_row, ensure_ascii=False)
    cursor.execute(
        """
        INSERT INTO `load_rejected_records`
            (`run_id`, `dataset_name`, `source_row_number`, `record_id`,
             `rejection_category`, `rejection_reason`, `raw_record_json`)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (run_id, dataset_name, row_num, record_id, category, reason, raw_json),
    )
    rejected_export.append(
        {
            "run_id": run_id,
            "dataset_name": dataset_name,
            "source_row_number": row_num,
            "record_id": record_id or "",
            "rejection_category": category,
            "rejection_reason": reason,
            "raw_record_json": raw_json,
        }
    )


def _read_csv_rows(csv_path: Path) -> list[dict[str, str]]:
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        return list(reader)


def _validate_and_load_dataset(conn, run_id: str, dataset_name: str, csv_path: Path,
                               table_name: str, pk_col: str, rejected_export: list[dict]) -> dict:
    if not csv_path.exists():
        raise FileNotFoundError(f"Cleaned dataset not found: {csv_path}")

    rows = _read_csv_rows(csv_path)
    source_count = len(rows)
    inserted = 0
    rejected = 0
    duplicates = 0
    already_loaded = 0
    notes: list[str] = []

    cursor = conn.cursor()
    try:
        existing_pks = _fetch_existing_set(cursor, table_name, pk_col)
        seen_pks_in_file: set[str] = set()

        # Pre-load FK / UNIQUE reference sets
        existing_emails = _fetch_existing_set(cursor, "Customers", "email") if dataset_name == "customers" else set()
        seen_emails_in_file: set[str] = set()
        existing_phones = _fetch_existing_set(cursor, "Customers", "phone_number") if dataset_name == "customers" else set()
        seen_phones_in_file: set[str] = set()
        existing_branch_names = _fetch_existing_set(cursor, "Branches", "branch_name") if dataset_name in ("branches", "accounts") else set()
        seen_branch_names_in_file: set[str] = set()
        existing_customer_ids = _fetch_existing_set(cursor, "Customers", "customer_id") if dataset_name == "accounts" else set()
        existing_account_ids = _fetch_existing_set(cursor, "Accounts", "account_id") if dataset_name == "transactions" else set()

        for row_num, raw in enumerate(rows, start=1):
            pk_val = _clean_str(raw.get(pk_col))
            if not pk_val:
                rejected += 1
                _insert_rejection(
                    cursor, run_id, dataset_name, row_num, None,
                    "NULL_REQUIRED", f"Missing primary key {pk_col}", raw, rejected_export
                )
                continue

            if pk_val in seen_pks_in_file:
                duplicates += 1
                rejected += 1
                _insert_rejection(
                    cursor, run_id, dataset_name, row_num, pk_val,
                    "DUPLICATE_PK", f"Duplicate {pk_col} within source CSV file", raw, rejected_export
                )
                continue
            seen_pks_in_file.add(pk_val)

            if pk_val in existing_pks:
                # Idempotent restart behavior: keep existing record untouched, do not double-insert
                already_loaded += 1
                duplicates += 1
                continue

            # Dataset-specific validation and INSERT
            if dataset_name == "customers":
                name = _clean_str(raw.get("customer_name"))
                email = _clean_str(raw.get("email"))
                phone = _clean_str(raw.get("phone_number"))
                city = _clean_str(raw.get("city"))
                state = _clean_str(raw.get("state"))
                reg_date, err = _parse_date(_clean_str(raw.get("registration_date")))
                if not all([name, email, city, state]) or err:
                    rejected += 1
                    _insert_rejection(
                        cursor, run_id, dataset_name, row_num, pk_val,
                        "INVALID_FORMAT" if err else "NULL_REQUIRED",
                        err or "Missing required column in Customers", raw, rejected_export
                    )
                    continue
                email_l = email.lower()
                if email_l in existing_emails or email_l in seen_emails_in_file:
                    duplicates += 1
                    rejected += 1
                    _insert_rejection(
                        cursor, run_id, dataset_name, row_num, pk_val,
                        "DUPLICATE_UNIQUE", f"Duplicate customer email: {email_l}", raw, rejected_export
                    )
                    continue
                if phone and (phone in existing_phones or phone in seen_phones_in_file):
                    duplicates += 1
                    rejected += 1
                    _insert_rejection(
                        cursor, run_id, dataset_name, row_num, pk_val,
                        "DUPLICATE_UNIQUE", f"Duplicate customer phone_number: {phone}", raw, rejected_export
                    )
                    continue
                insert_sql = """
                    INSERT INTO `Customers`
                        (`customer_id`, `customer_name`, `email`, `phone_number`,
                         `city`, `state`, `registration_date`)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                """
                params = (pk_val, name, email_l, phone, city, state, reg_date)
                seen_emails_in_file.add(email_l)
                if phone:
                    seen_phones_in_file.add(phone)

            elif dataset_name == "branches":
                bname = _clean_str(raw.get("branch_name"))
                city = _clean_str(raw.get("city"))
                state = _clean_str(raw.get("state"))
                manager = _clean_str(raw.get("branch_manager"))
                if not all([bname, city, state, manager]):
                    rejected += 1
                    _insert_rejection(
                        cursor, run_id, dataset_name, row_num, pk_val,
                        "NULL_REQUIRED", "Missing required column in Branches", raw, rejected_export
                    )
                    continue
                if bname in existing_branch_names or bname in seen_branch_names_in_file:
                    duplicates += 1
                    rejected += 1
                    _insert_rejection(
                        cursor, run_id, dataset_name, row_num, pk_val,
                        "DUPLICATE_UNIQUE", f"Duplicate branch_name: {bname}", raw, rejected_export
                    )
                    continue
                insert_sql = """
                    INSERT INTO `Branches`
                        (`branch_id`, `branch_name`, `city`, `state`, `branch_manager`)
                    VALUES (%s, %s, %s, %s, %s)
                """
                params = (pk_val, bname, city, state, manager)
                seen_branch_names_in_file.add(bname)

            elif dataset_name == "accounts":
                cust_id = _clean_str(raw.get("customer_id"))
                acc_type = _clean_str(raw.get("account_type"))
                bname = _clean_str(raw.get("branch_name"))
                open_date, derr = _parse_date(_clean_str(raw.get("account_open_date")))
                acc_status = _clean_str(raw.get("account_status"))
                bal, berr = _parse_decimal(_clean_str(raw.get("available_balance")))
                if not all([cust_id, acc_type, bname, acc_status]) or derr or berr:
                    rejected += 1
                    _insert_rejection(
                        cursor, run_id, dataset_name, row_num, pk_val,
                        "INVALID_FORMAT" if (derr or berr) else "NULL_REQUIRED",
                        derr or berr or "Missing required column in Accounts", raw, rejected_export
                    )
                    continue
                if cust_id not in existing_customer_ids:
                    rejected += 1
                    _insert_rejection(
                        cursor, run_id, dataset_name, row_num, pk_val,
                        "MISSING_FK", f"customer_id {cust_id} not found in Customers", raw, rejected_export
                    )
                    continue
                if bname not in existing_branch_names:
                    rejected += 1
                    _insert_rejection(
                        cursor, run_id, dataset_name, row_num, pk_val,
                        "MISSING_FK", f"branch_name {bname!r} not found in Branches", raw, rejected_export
                    )
                    continue
                if acc_type not in ALLOWED_ACCOUNT_TYPES:
                    rejected += 1
                    _insert_rejection(
                        cursor, run_id, dataset_name, row_num, pk_val,
                        "CHECK_CONSTRAINT", f"Invalid account_type: {acc_type!r}", raw, rejected_export
                    )
                    continue
                if acc_status not in ALLOWED_ACCOUNT_STATUS:
                    rejected += 1
                    _insert_rejection(
                        cursor, run_id, dataset_name, row_num, pk_val,
                        "CHECK_CONSTRAINT", f"Invalid account_status: {acc_status!r}", raw, rejected_export
                    )
                    continue
                insert_sql = """
                    INSERT INTO `Accounts`
                        (`account_id`, `customer_id`, `account_type`, `branch_name`,
                         `account_open_date`, `account_status`, `available_balance`)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                """
                params = (pk_val, cust_id, acc_type, bname, open_date, acc_status, bal)

            elif dataset_name == "transactions":
                acc_id = _clean_str(raw.get("account_id"))
                tdate, derr = _parse_date(_clean_str(raw.get("transaction_date")))
                ttime, terr = _parse_time(_clean_str(raw.get("transaction_time")))
                ttype = _clean_str(raw.get("transaction_type"))
                amt, aerr = _parse_decimal(_clean_str(raw.get("transaction_amount")))
                tmode = _clean_str(raw.get("transaction_mode"))
                merchant = _clean_str(raw.get("merchant_name"))
                location = _clean_str(raw.get("transaction_location"))
                tstatus = _clean_str(raw.get("transaction_status"))
                if not all([acc_id, ttype, tmode, tstatus]) or derr or terr or aerr:
                    rejected += 1
                    _insert_rejection(
                        cursor, run_id, dataset_name, row_num, pk_val,
                        "INVALID_FORMAT" if (derr or terr or aerr) else "NULL_REQUIRED",
                        derr or terr or aerr or "Missing required column in Transactions", raw, rejected_export
                    )
                    continue
                if acc_id not in existing_account_ids:
                    rejected += 1
                    _insert_rejection(
                        cursor, run_id, dataset_name, row_num, pk_val,
                        "MISSING_FK", f"account_id {acc_id} not found in Accounts", raw, rejected_export
                    )
                    continue
                if ttype not in ALLOWED_TXN_TYPES:
                    rejected += 1
                    _insert_rejection(
                        cursor, run_id, dataset_name, row_num, pk_val,
                        "CHECK_CONSTRAINT", f"Invalid transaction_type: {ttype!r}", raw, rejected_export
                    )
                    continue
                if tmode not in ALLOWED_TXN_MODES:
                    rejected += 1
                    _insert_rejection(
                        cursor, run_id, dataset_name, row_num, pk_val,
                        "CHECK_CONSTRAINT", f"Invalid transaction_mode: {tmode!r}", raw, rejected_export
                    )
                    continue
                if tstatus not in ALLOWED_TXN_STATUS:
                    rejected += 1
                    _insert_rejection(
                        cursor, run_id, dataset_name, row_num, pk_val,
                        "CHECK_CONSTRAINT", f"Invalid transaction_status: {tstatus!r}", raw, rejected_export
                    )
                    continue
                if amt == Decimal("0.00"):
                    rejected += 1
                    _insert_rejection(
                        cursor, run_id, dataset_name, row_num, pk_val,
                        "CHECK_CONSTRAINT", "Zero transaction_amount is not allowed", raw, rejected_export
                    )
                    continue
                insert_sql = """
                    INSERT INTO `Transactions`
                        (`transaction_id`, `account_id`, `transaction_date`, `transaction_time`,
                         `transaction_type`, `transaction_amount`, `transaction_mode`,
                         `merchant_name`, `transaction_location`, `transaction_status`)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """
                params = (pk_val, acc_id, tdate, ttime, ttype, amt, tmode, merchant, location, tstatus)
            else:
                raise ValueError(f"Unsupported dataset: {dataset_name}")

            # Row-level savepoint so a single DB error never breaks the whole valid batch
            sp_name = f"sp_{dataset_name}_{row_num}"
            cursor.execute(f"SAVEPOINT `{sp_name}`")
            try:
                cursor.execute(insert_sql, params)
                cursor.execute(f"RELEASE SAVEPOINT `{sp_name}`")
                inserted += 1
                existing_pks.add(pk_val)
            except MySQLError as exc:
                cursor.execute(f"ROLLBACK TO SAVEPOINT `{sp_name}`")
                cursor.execute(f"RELEASE SAVEPOINT `{sp_name}`")
                rejected += 1
                cat = "DUPLICATE_PK" if exc.errno == 1062 else (
                    "MISSING_FK" if exc.errno == 1452 else (
                        "CHECK_CONSTRAINT" if exc.errno == 3819 else "DB_ERROR"
                    )
                )
                if exc.errno == 1062:
                    duplicates += 1
                _insert_rejection(
                    cursor, run_id, dataset_name, row_num, pk_val,
                    cat, f"MySQL errno {exc.errno}: {exc.msg}", raw, rejected_export
                )

        if already_loaded > 0 and inserted == 0 and rejected == 0:
            status = "SKIPPED_ALREADY_LOADED"
            notes.append("All source records already present; idempotent run inserted 0 duplicates.")
        elif rejected > 0 and inserted > 0:
            status = "PARTIAL_SUCCESS"
            notes.append(f"{rejected} record(s) quarantined in load_rejected_records.")
        elif rejected > 0 and inserted == 0:
            status = "FAILED_ALL_REJECTED"
            notes.append(f"All {rejected} record(s) rejected.")
        else:
            status = "SUCCESS"
            notes.append("All new valid records loaded cleanly.")

        cursor.execute(
            """
            INSERT INTO `load_audit_log`
                (`run_id`, `dataset_name`, `source_record_count`, `inserted_records`,
                 `rejected_records`, `duplicate_records`, `already_loaded_records`,
                 `loading_status`, `notes`)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                run_id, dataset_name, source_count, inserted, rejected,
                duplicates, already_loaded, status, " | ".join(notes),
            ),
        )
        conn.commit()
        return {
            "run_id": run_id,
            "dataset_name": dataset_name,
            "source_record_count": source_count,
            "inserted_records": inserted,
            "rejected_records": rejected,
            "duplicate_records": duplicates,
            "already_loaded_records": already_loaded,
            "loading_status": status,
        }
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()


def _export_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Load cleaned banking CSV datasets into MySQL.")
    parser.add_argument("--skip-ddl", action="store_true", help="Skip running create_database.sql and create_tables.sql")
    args = parser.parse_args()

    ensure_output_dirs()
    run_id = f"LOAD_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    print(f"=== Starting MySQL Load Run: {run_id} ===")

    if not args.skip_ddl:
        server_conn = get_mysql_connection(include_database=False)
        try:
            n_db = execute_sql_script(server_conn, CREATE_DATABASE_SQL)
            print(f"[DDL] Executed create_database.sql ({n_db} statements)")
        finally:
            server_conn.close()

    conn = get_mysql_connection(include_database=True)
    summary_rows: list[dict] = []
    rejected_export: list[dict] = []

    try:
        if not args.skip_ddl:
            n_tbl = execute_sql_script(conn, CREATE_TABLES_SQL)
            print(f"[DDL] Executed create_tables.sql ({n_tbl} statements)")

        for dataset_name, filename, table_name, pk_col in DATASET_LOAD_ORDER:
            csv_path = DATASETS_CLEANED_DIR / filename
            summary = _validate_and_load_dataset(
                conn, run_id, dataset_name, csv_path, table_name, pk_col, rejected_export
            )
            summary_rows.append(summary)
            print(
                f"[LOAD] {dataset_name:12s} | src={summary['source_record_count']:4d} "
                f"| ins={summary['inserted_records']:4d} | rej={summary['rejected_records']:3d} "
                f"| dup={summary['duplicate_records']:3d} | existing={summary['already_loaded_records']:4d} "
                f"| {summary['loading_status']}"
            )
    finally:
        conn.close()

    summary_csv = REPORTS_DIR / "database_loading_summary.csv"
    _export_csv(
        summary_csv,
        [
            "run_id",
            "dataset_name",
            "source_record_count",
            "inserted_records",
            "rejected_records",
            "duplicate_records",
            "already_loaded_records",
            "loading_status",
        ],
        summary_rows,
    )
    print(f"[REPORT] Exported {summary_csv}")

    if rejected_export:
        rej_csv = REPORTS_DIR / "rejected_records_detail.csv"
        _export_csv(
            rej_csv,
            [
                "run_id",
                "dataset_name",
                "source_row_number",
                "record_id",
                "rejection_category",
                "rejection_reason",
                "raw_record_json",
            ],
            rejected_export,
        )
        print(f"[REPORT] Exported {rej_csv} ({len(rejected_export)} rows)")
    else:
        print("[REPORT] 0 rejected records in this load run.")


if __name__ == "__main__":
    main()
