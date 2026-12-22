"""Execute all 15 Mission 03 SQL investigation queries and export results.

Reads Q01-Q15 directly from `investigation_queries.sql`, runs them against
`Banking_Transaction_System`, exports:
  - All 15 individual query CSVs under `sql_results/`
  - All 6 required summary CSVs named in the hackathon brief:
      account_transaction_summary.csv
      top_10_accounts.csv
      customer_debit_credit.csv
      branch_analysis.csv
      failed_transactions.csv
      monthly_transaction_trends.csv
  - Investigation KPI summary (`reports/investigation_kpis.csv`) and
    Markdown report (`reports/investigation_summary.md`).
"""

from __future__ import annotations

import csv
import re
from decimal import Decimal
from pathlib import Path

from config import INVESTIGATION_QUERIES_SQL, REPORTS_DIR, SQL_RESULTS_DIR, ensure_output_dirs
from db_connection import get_mysql_connection

QUERY_HEADER_RE = re.compile(r"^--\s*(Q\d{2}):\s*(.+)$")

INDIVIDUAL_FILENAMES = {
    "Q01": "q01_account_transaction_summary.csv",
    "Q02": "q02_top_10_accounts.csv",
    "Q03": "q03_customer_debit.csv",
    "Q04": "q04_customer_credit.csv",
    "Q05": "q05_payment_mode_activity.csv",
    "Q06": "q06_branch_analysis.csv",
    "Q07": "q07_failed_transactions_by_account.csv",
    "Q08": "q08_high_daily_debit_accounts.csv",
    "Q09": "q09_accounts_without_transactions.csv",
    "Q10": "q10_daily_transaction_trends.csv",
    "Q11": "q11_monthly_transaction_trends.csv",
    "Q12": "q12_top_active_customers.csv",
    "Q13": "q13_location_analysis.csv",
    "Q14": "q14_repeated_failed_transactions.csv",
    "Q15": "q15_mom_increasing_accounts.csv",
}

REQUIRED_ALIAS_EXPORTS = {
    "Q01": "account_transaction_summary.csv",
    "Q02": "top_10_accounts.csv",
    "Q06": "branch_analysis.csv",
    "Q07": "failed_transactions.csv",
    "Q11": "monthly_transaction_trends.csv",
}

CUSTOMER_DEBIT_CREDIT_SQL = """
SELECT
    c.customer_id,
    c.customer_name,
    c.city,
    c.state,
    COUNT(DISTINCT a.account_id) AS total_accounts,
    COUNT(t.transaction_id) AS total_transactions,
    COUNT(CASE WHEN t.transaction_type = 'Debit' THEN t.transaction_id END) AS debit_count,
    ROUND(COALESCE(SUM(CASE WHEN t.transaction_type = 'Debit' THEN t.transaction_amount ELSE 0 END), 0), 2) AS total_debit_amount,
    COUNT(CASE WHEN t.transaction_type = 'Credit' THEN t.transaction_id END) AS credit_count,
    ROUND(COALESCE(SUM(CASE WHEN t.transaction_type = 'Credit' THEN t.transaction_amount ELSE 0 END), 0), 2) AS total_credit_amount,
    ROUND(
        COALESCE(SUM(CASE WHEN t.transaction_type = 'Credit' THEN t.transaction_amount ELSE 0 END), 0)
        - COALESCE(SUM(CASE WHEN t.transaction_type = 'Debit' THEN t.transaction_amount ELSE 0 END), 0),
        2
    ) AS net_cashflow_amount,
    SUM(CASE WHEN t.transaction_status = 'Failed' THEN 1 ELSE 0 END) AS failed_count
FROM `Customers` c
LEFT JOIN `Accounts` a ON c.customer_id = a.customer_id
LEFT JOIN `Transactions` t ON a.account_id = t.account_id
GROUP BY c.customer_id, c.customer_name, c.city, c.state
ORDER BY (total_debit_amount + ABS(total_credit_amount)) DESC, c.customer_id ASC
"""

KPI_SQL = """
SELECT
    (SELECT COUNT(*) FROM `Customers`) AS total_customers,
    (SELECT COUNT(*) FROM `Branches`) AS total_branches,
    (SELECT COUNT(*) FROM `Accounts`) AS total_accounts,
    (SELECT COUNT(*) FROM `Transactions`) AS total_transactions,
    (SELECT COUNT(*) FROM `Transactions` WHERE transaction_status = 'Success') AS successful_transactions,
    (SELECT COUNT(*) FROM `Transactions` WHERE transaction_status = 'Failed') AS failed_transactions,
    (SELECT COUNT(*) FROM `Transactions` WHERE transaction_status = 'Pending') AS pending_transactions,
    (SELECT ROUND(COALESCE(SUM(transaction_amount), 0), 2) FROM `Transactions` WHERE transaction_type = 'Debit') AS total_debit_amount,
    (SELECT ROUND(COALESCE(SUM(transaction_amount), 0), 2) FROM `Transactions` WHERE transaction_type = 'Credit') AS total_credit_amount,
    (SELECT ROUND(COALESCE(SUM(transaction_amount), 0), 2) FROM `Transactions` WHERE transaction_type = 'Credit' AND transaction_amount < 0) AS reversal_credit_adjustments,
    (SELECT COUNT(*) FROM `Accounts` a LEFT JOIN `Transactions` t ON a.account_id = t.account_id WHERE t.transaction_id IS NULL) AS accounts_without_transactions
"""


def parse_investigation_queries(sql_path: Path) -> list[tuple[str, str, str]]:
    """Parse `-- Qxx: Title` blocks from investigation_queries.sql."""
    lines = sql_path.read_text(encoding="utf-8").splitlines()
    queries: list[tuple[str, str, str]] = []
    current_id: str | None = None
    current_title: str = ""
    buffer: list[str] = []

    def flush():
        if current_id and buffer:
            sql_body = "\n".join(buffer).strip().rstrip(";").strip()
            if sql_body:
                queries.append((current_id, current_title, sql_body))

    for line in lines:
        match = QUERY_HEADER_RE.match(line.strip())
        if match:
            flush()
            current_id = match.group(1)
            current_title = match.group(2).strip()
            buffer = []
            continue
        if current_id is not None:
            if line.strip().startswith("--"):
                continue
            buffer.append(line)
    flush()
    return queries


def _format_cell(val, col_name: str = ""):
    if val is None:
        return ""
    if isinstance(val, Decimal):
        if val == val.to_integral_value() and col_name.endswith(
            ("_count", "_transactions", "_txns", "_accounts", "_days")
        ):
            return str(int(val))
        return f"{val:.2f}"
    return str(val)


def _write_csv(path: Path, columns: list[str], rows: list[tuple]) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(columns)
        for row in rows:
            writer.writerow([_format_cell(v, c) for v, c in zip(row, columns)])


def _markdown_table(columns: list[str], rows: list[tuple], max_rows: int = 10) -> str:
    subset = rows[:max_rows]
    if not subset:
        return "_No rows returned._"
    header = "| " + " | ".join(columns) + " |"
    sep = "| " + " | ".join(["---"] * len(columns)) + " |"
    body = ["| " + " | ".join(_format_cell(v, c) for v, c in zip(r, columns)) + " |" for r in subset]
    return "\n".join([header, sep, *body])


def main() -> None:
    ensure_output_dirs()
    queries = parse_investigation_queries(INVESTIGATION_QUERIES_SQL)
    print(f"Parsed {len(queries)} queries from {INVESTIGATION_QUERIES_SQL.name}")

    conn = get_mysql_connection(include_database=True)
    cursor = conn.cursor()
    results_map: dict[str, tuple[str, list[str], list[tuple]]] = {}

    try:
        for qid, title, sql in queries:
            cursor.execute(sql)
            cols = [desc[0] for desc in cursor.description]
            rows = cursor.fetchall()
            results_map[qid] = (title, cols, rows)

            indiv_path = SQL_RESULTS_DIR / INDIVIDUAL_FILENAMES[qid]
            _write_csv(indiv_path, cols, rows)

            alias_note = ""
            if qid in REQUIRED_ALIAS_EXPORTS:
                alias_path = SQL_RESULTS_DIR / REQUIRED_ALIAS_EXPORTS[qid]
                _write_csv(alias_path, cols, rows)
                alias_note = f" + {alias_path.name}"

            print(f"[{qid}] {len(rows):4d} rows -> {indiv_path.name}{alias_note}")

        # Combined customer_debit_credit.csv
        cursor.execute(CUSTOMER_DEBIT_CREDIT_SQL)
        cdc_cols = [d[0] for d in cursor.description]
        cdc_rows = cursor.fetchall()
        cdc_path = SQL_RESULTS_DIR / "customer_debit_credit.csv"
        _write_csv(cdc_path, cdc_cols, cdc_rows)
        print(f"[CDC] {len(cdc_rows):4d} rows -> {cdc_path.name}")

        # Portfolio KPIs
        cursor.execute(KPI_SQL)
        kpi_cols = [d[0] for d in cursor.description]
        kpi_vals = cursor.fetchone()
        kpis = dict(zip(kpi_cols, kpi_vals))
        kpi_csv = REPORTS_DIR / "investigation_kpis.csv"
        _write_csv(kpi_csv, ["metric", "value"], list(kpis.items()))
        print(f"[KPI] Exported {kpi_csv.name}")
    finally:
        cursor.close()
        conn.close()

    # Generate concise Markdown summary report
    report_md = REPORTS_DIR / "investigation_summary.md"
    md_parts = [
        "# SQL Investigation Summary Report – Banking Transaction System",
        "",
        "Generated directly from MySQL query executions against `Banking_Transaction_System`.",
        "",
        "## 1. Portfolio Overview KPIs",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Total Customers | {kpis['total_customers']} |",
        f"| Total Branches | {kpis['total_branches']} |",
        f"| Total Accounts | {kpis['total_accounts']} |",
        f"| Total Transactions | {kpis['total_transactions']} |",
        f"| Successful Transactions | {kpis['successful_transactions']} |",
        f"| Failed Transactions | {kpis['failed_transactions']} |",
        f"| Pending Transactions | {kpis['pending_transactions']} |",
        f"| Total Debit Amount | ₹{_format_cell(kpis['total_debit_amount'])} |",
        f"| Total Credit Amount (Net) | ₹{_format_cell(kpis['total_credit_amount'])} |",
        f"| Refund/Reversal Credit Adjustments | ₹{_format_cell(kpis['reversal_credit_adjustments'])} |",
        f"| Accounts Without Transactions | {kpis['accounts_without_transactions']} |",
        "",
        "## 2. Top 10 Active Accounts (Q02)",
        "",
        _markdown_table(results_map["Q02"][1], results_map["Q02"][2], max_rows=10),
        "",
        "## 3. Branch-wise Activity (Q06)",
        "",
        _markdown_table(results_map["Q06"][1], results_map["Q06"][2], max_rows=15),
        "",
        "## 4. Payment Mode Summary (Q05)",
        "",
        _markdown_table(results_map["Q05"][1], results_map["Q05"][2], max_rows=10),
        "",
        "## 5. Repeated Failed Transactions (Q14)",
        "",
        _markdown_table(results_map["Q14"][1], results_map["Q14"][2], max_rows=15),
        "",
        "## 6. Month-over-Month Transaction Trends (Q11)",
        "",
        _markdown_table(results_map["Q11"][1], results_map["Q11"][2], max_rows=12),
        "",
        "## 7. Unusually High Daily Debit Accounts (Q08 – Top 15)",
        "",
        _markdown_table(results_map["Q08"][1], results_map["Q08"][2], max_rows=15),
        "",
        "## 8. Executed Query Catalog",
        "",
        "| Query ID | Title | Rows Returned | Export File |",
        "| --- | --- | --- | --- |",
    ]
    for qid in sorted(results_map.keys()):
        title, _, rows = results_map[qid]
        md_parts.append(f"| {qid} | {title} | {len(rows)} | `sql_results/{INDIVIDUAL_FILENAMES[qid]}` |")

    report_md.write_text("\n".join(md_parts) + "\n", encoding="utf-8")
    print(f"[REPORT] Exported {report_md}")


if __name__ == "__main__":
    main()
