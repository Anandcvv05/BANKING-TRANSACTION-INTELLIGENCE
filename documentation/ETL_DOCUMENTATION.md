# ETL Architecture & Implementation Documentation

## 1. Project Overview

The **Banking Transaction Intelligence System** (Model Hackathon – Day 02, 22-12-2026) processes customer, branch, account, and transaction datasets to enable transaction investigation, suspicious activity monitoring, and interactive dashboards.

## 2. Assigned Role

**Member 1 – Python ETL & Data Quality Engineer (Mission 01)**

Responsibilities:
- Ingest and profile all four original banking CSV datasets (`customers.csv`, `accounts.csv`, `branches.csv`, `transactions.csv`).
- Identify and document duplicates, missing values, format errors, and referential integrity violations.
- Differentiate exact duplicate records, conflicting duplicate primary IDs, and potentially legitimate repeated transactions.
- Validate negative, zero, and unusually high transaction amounts (preserving refund/reversal candidates for review).
- Standardize text fields, emails, phone numbers, dates (`YYYY-MM-DD`), times (`HH:MM:SS`), numeric amounts, and categorical domain values.
- Classify every record as `VALID`, `INVALID`, or `INCOMPLETE` with clear audit reasons.
- Export MySQL-ready cleaned CSV datasets and comprehensive data-quality/processing reports.

## 3. ETL Architecture Flow

```text
+-------------------------------------------------------------------+
|                     data/raw/ (READ-ONLY)                         |
|  customers.csv | branches.csv | accounts.csv | transactions.csv   |
+---------------------------------+---------------------------------+
                                  |
                                  v
                     +-------------------------+
                     |    STAGE 1: EXTRACT     |
                     |  Existence check, UTF-8 |
                     |  fallback, SHA-256 hash |
                     +------------+------------+
                                  |
                                  v
                     +-------------------------+
                     |    STAGE 2: EXPLORE     |
                     |  Profiling, duplicates, |
                     |  missing cells, formats |
                     +------------+------------+
                                  |
                                  v
                     +-------------------------+
                     |   STAGE 3: VALIDATE     |
                     |  PK/FK, duplicates,     |
                     |  amounts, domains, R06  |
                     +------------+------------+
                                  |
                                  v
                     +-------------------------+
                     |     STAGE 4: CLEAN      |
                     |  Trim, case, ISO dates/ |
                     |  times, numeric parse   |
                     +------------+------------+
                                  |
                                  v
                     +-------------------------+
                     |   STAGE 5: CLASSIFY     |
                     |  VALID / INVALID /      |
                     |  INCOMPLETE precedence  |
                     +------------+------------+
                                  |
                                  v
                     +-------------------------+
                     | STAGE 6: DQ REPORTS     |
                     |  report, summary CSVs   |
                     +------------+------------+
                                  |
                                  v
                     +-------------------------+
                     | STAGE 7: EXPORT CLEANED |
                     |  4 MySQL-ready CSVs +   |
                     |  SHA-256 raw verify     |
                     +------------+------------+
                                  |
                                  v
                     +-------------------------+
                     |  STAGE 8: FINAL SUMMARY |
                     |  processing_summary.csv |
                     |  & logs/etl_pipeline.log|
                     +-------------------------+
```

## 4. Module Breakdown (`python/`)

| Module | Responsibility |
|---|---|
| `config.py` | Paths, canonical schemas, required columns, column aliases, domain mappings, thresholds, encodings, and report column contracts. |
| `utils.py` | Logging setup, directory creation, SHA-256 hashing, encoding-safe CSV loading, flexible date/time/numeric/phone/email parsers, text standardization, and issue builder. |
| `data_exploration.py` | Per-dataset profiling: row/column counts, inferred types, exact duplicate rows, duplicate PKs, missing values, unique counts, format anomalies, and referential integrity scan. |
| `data_validation.py` | Domain validation rules, exact vs conflicting vs legitimate duplicate handling, FK checks, refund/reversal vs ambiguous negative handling, high-value/IQR outliers, inactive/blocked account alerts, and classification. |
| `data_cleaning.py` | Non-mutating standardization of text, identifiers, emails, phones, dates, times, numeric amounts, and categorical domains; defensive unique-PK filter for cleaned outputs. |
| `data_quality_report.py` | Builders for `data_quality_report.csv`, `data_quality_summary.csv`, `processing_summary.csv`, and UTF-8 MySQL-compatible CSV export. |
| `etl_pipeline.py` | Orchestrator executing all 8 stages in strict order with CLI flags, idempotent reruns, raw SHA-256 immutability verification, and exception logging. |

## 5. Dataset Descriptions

Expected datasets in `data/raw/` (per Day 02 Hackathon Data Pack):

1. **`customers.csv`** — Customer Master (`customer_id` PK)
2. **`branches.csv`** — Branch Master (`branch_id` PK)
3. **`accounts.csv`** — Account Master (`account_id` PK, `customer_id` FK -> Customers, `branch_name` reference -> Branches)
4. **`transactions.csv`** — Transaction Logs (`transaction_id` PK, `account_id` FK -> Accounts)

## 6. Reliability, Reruns & Raw Data Protection

- **Raw immutability:** Raw files are read with `dtype=str, keep_default_na=False` so original formats are never altered; SHA-256 hashes are computed before extraction and re-verified after export.
- **Safe reruns:** Output CSVs in `data/processed/` and `data/reports/` are cleanly overwritten deterministically on each run without duplicating records.
- **Auto directory creation:** Missing output directories (`data/processed`, `data/reports`, `logs`) are created automatically.
- **Encoding resilience:** Fallback order `utf-8-sig -> utf-8 -> cp1252 -> latin-1`.
- **MySQL readiness:** Canonical snake_case column names, `YYYY-MM-DD` dates, `HH:MM:SS` times, `%.2f` numeric formatting, UTF-8 without BOM, LF line endings, and guaranteed unique primary keys.

## 7. Scaling Considerations (Millions of Records)

To scale beyond hackathon dataset sizes:
1. Replace full in-memory loads with chunked reads (`pandas.read_csv(..., chunksize=100_000)`) or Polars/PySpark.
2. Persist high-water marks / batch checkpoint IDs in a metadata table for restartability (addressing Incident 05).
3. Stage batch outputs into MySQL staging tables and perform idempotent `INSERT ... ON DUPLICATE KEY UPDATE` or partition-based loads.

## 8. Challenges & Solutions

| Challenge | Solution |
|---|---|
| Duplicate `transaction_id`s could represent retries OR conflicting corrupt entries | Compare normalized attribute signatures to split exact duplicates, conflicting IDs, and distinct-ID repeated events. |
| Negative amounts could be refunds/reversals OR entry errors | Inspect reversal keywords across merchant/type/status/description fields to keep reversal candidates flagged for review while quarantining ambiguous negatives. |
| Real raw CSV files were not present in the initial GitHub repo | Pipeline validates file existence explicitly and fails fast with clear errors. Per user request, deterministic synthetic hackathon-aligned datasets were generated in `data/raw/` (gitignored) matching the Day 02 Data Pack schema and embedding all incident scenarios; official bank/hackathon CSVs can replace them at any time. |

## 9. Actual Execution & Verification Results

- **Raw inputs ingested:** `customers.csv` (134), `branches.csv` (15), `accounts.csv` (196), `transactions.csv` (1,578) — **1,923** total records.
- **Eligible unique records exported:** `cleaned_customers.csv` (119), `cleaned_branches.csv` (11), `cleaned_accounts.csv` (179), `cleaned_transactions.csv` (1,523) — **1,832** total records.
- **Excluded records:** **91** total (**78** `INVALID`, **13** `INCOMPLETE`), all documented in `data/reports/data_quality_report.csv` (373 issue/alert rows including non-blocking `HIGH_VALUE_TRANSACTION`, `POTENTIAL_REVERSAL_AMOUNT`, `INACTIVE_OR_BLOCKED_ACCOUNT_TXN`, and `NON_SUCCESS_TRANSACTION` flags).
- **Stage telemetry:** `data/reports/processing_summary.csv` (27 rows, all `SUCCESS`).
- **Integrity checks:** Zero duplicate primary keys across all 4 cleaned CSVs; 100% FK integrity (`accounts -> customers`, `accounts -> branches`, `transactions -> accounts`); raw SHA-256 checksums verified unchanged before and after export.
- **Test suite:** `pytest tests/ -v` -> **11 passed in 0.81s**.
