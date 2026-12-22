# Banking Transaction Intelligence System

**Model Hackathon – Day 02 (22-12-2026)**
**Module:** Member 1 – Python ETL & Data Quality Engineering (Mission 01)

A production-quality Python ETL and Data Quality pipeline that ingests banking master and transaction datasets, profiles data quality, differentiates duplicates, validates referential integrity and financial amounts, standardizes formats for MySQL loading, classifies records, and generates detailed audit reports.

## Technologies Used

- Python 3.12
- Pandas & NumPy
- `pathlib`, `logging`, `datetime`, `hashlib`
- `pytest`

## Folder Structure

```text
BANKING-TRANSACTION-INTELLIGENCE/
├── dashboard/              # Team dashboard deliverables (Mission 05)
├── data/
│   ├── raw/                # Original read-only CSVs (synthetic demo data)
│   ├── processed/          # MySQL-ready cleaned CSV outputs
│   └── reports/            # Data-quality & processing summary CSVs
├── database/               # Team MySQL database artifacts (Mission 02)
├── documentation/          # ETL, DQ rules, data dictionary & guide
│   ├── ETL_DOCUMENTATION.md
│   ├── DATA_QUALITY_DOCUMENTATION.md
│   ├── DATA_DICTIONARY.md
│   └── EXECUTION_GUIDE.md
├── logs/
│   └── etl_pipeline.log    # Execution & audit logs
├── python/                 # Modular Python ETL & DQ source code
│   ├── config.py
│   ├── utils.py
│   ├── data_exploration.py
│   ├── data_validation.py
│   ├── data_cleaning.py
│   ├── data_quality_report.py
│   └── etl_pipeline.py
├── screenshots/            # Execution screenshots for submission
├── sql/                    # Team SQL investigation queries (Mission 03)
├── tests/
│   └── test_etl_pipeline.py
├── requirements.txt
├── .gitignore
└── README.md
```

## ETL Workflow

```text
EXTRACT -> EXPLORE -> VALIDATE -> CLEAN -> CLASSIFY -> GENERATE REPORTS -> EXPORT CLEANED CSV FILES -> FINAL SUMMARY
```

## Key Data-Quality Features

- **Encoding-safe ingestion:** Fallback support (`utf-8-sig`, `utf-8`, `cp1252`, `latin-1`) with raw string preservation (`dtype=str`).
- **Raw data protection:** Never mutates `data/raw/`; verifies SHA-256 checksums before and after execution.
- **Intelligent duplicate handling:** Distinguishes exact duplicates, conflicting duplicate primary IDs, and distinct-ID potentially legitimate repeated transactions.
- **Referential integrity checks:** Flags unmatched `customer_id`, `account_id`, and `branch_name` (or `branch_id`) references without silently deleting records.
- **Smart amount validation:** Separates refund/reversal candidates from ambiguous negative amounts, zero amounts, high-value alerts, and IQR statistical outliers.
- **Inactive/blocked account alerts:** Retains valid transactions on `Inactive`/`Blocked` accounts while flagging them for Rule R06 investigation.
- **Consistent classification:** Tags every row `VALID`, `INVALID`, or `INCOMPLETE` with detailed audit reasons.
- **MySQL-ready outputs:** Canonical snake_case columns, `YYYY-MM-DD` dates, `HH:MM:SS` times, `%.2f` numeric formatting, UTF-8 without BOM, guaranteed unique primary keys.
- **Idempotent reruns:** Safe to execute repeatedly without duplicating outputs.

## Installation

```bash
pip install -r requirements.txt
```

## Execution

Place the four original datasets into `data/raw/`:
- `customers.csv`
- `accounts.csv`
- `branches.csv`
- `transactions.csv`

Then run:

```bash
python python/etl_pipeline.py
```

## Output Files

- `data/processed/cleaned_customers.csv`
- `data/processed/cleaned_accounts.csv`
- `data/processed/cleaned_branches.csv`
- `data/processed/cleaned_transactions.csv`
- `data/reports/data_quality_report.csv`
- `data/reports/data_quality_summary.csv`
- `data/reports/processing_summary.csv`
- `logs/etl_pipeline.log`

## Testing

```bash
pytest tests/ -v
```

## Documentation

- [ETL Documentation](documentation/ETL_DOCUMENTATION.md)
- [Data Quality Documentation](documentation/DATA_QUALITY_DOCUMENTATION.md)
- [Data Dictionary](documentation/DATA_DICTIONARY.md)
- [Execution Guide](documentation/EXECUTION_GUIDE.md)

## My Role & Contributions

**Member 1 – Python ETL & Data Quality Engineer:**
- Designed the modular ETL architecture and project structure.
- Built extraction, profiling, validation, duplicate differentiation, cleaning, classification, reporting, and MySQL-preparation modules.
- Implemented automated `pytest` tests verifying all core ETL and data-quality behaviors.
- Authored complete technical documentation and execution guides.
- **Dataset Status:** Since the initial GitHub repository contained no CSV files, deterministic synthetic hackathon-aligned datasets (matching the official Day 02 Data Pack schema and embedding all incident/anomaly scenarios) were generated in `data/raw/` and committed per explicit user request; swap them with official datasets anytime.

## Latest Verified Execution Results

| Dataset | Total | Valid (Cleaned) | Invalid | Incomplete | Duplicates Excluded | Missing Cells | Ref. Integrity Issues |
|---|---:|---:|---:|---:|---:|---:|---:|
| `customers` | 134 | 119 | 12 | 3 | 5 | 4 | 0 |
| `branches` | 15 | 11 | 3 | 1 | 3 | 1 | 0 |
| `accounts` | 196 | 179 | 15 | 2 | 5 | 2 | 6 |
| `transactions` | 1,578 | 1,523 | 48 | 7 | 13 | 14 | 9 |
| **Total** | **1,923** | **1,832** | **78** | **13** | **26** | **21** | **15** |

- `data/reports/data_quality_report.csv`: **373** detailed issue & alert rows.
- `data/reports/processing_summary.csv`: **27** stage telemetry rows (all `SUCCESS`).
- Automated tests (`pytest tests/ -v`): **11 passed in 0.81s**.
- Primary key uniqueness & cross-table FK integrity on cleaned outputs: **100% verified**.
- Raw file immutability (SHA-256 pre/post check): **verified unchanged**.