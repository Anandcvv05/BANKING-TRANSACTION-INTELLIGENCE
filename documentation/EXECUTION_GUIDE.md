# Execution Guide – Python ETL & Data Quality Module

## 1. Prerequisites

- Python `3.10+` (verified on Python `3.12`)
- `pip`
- Original banking raw CSV datasets placed in `data/raw/`:
  - `data/raw/customers.csv`
  - `data/raw/accounts.csv`
  - `data/raw/branches.csv`
  - `data/raw/transactions.csv`

> **Status Note:** Because the initial GitHub repository contained only `README.md`, deterministic synthetic hackathon-aligned CSV datasets were generated in `data/raw/` (gitignored) per user request and processed end-to-end. Replace those files in `data/raw/` with official datasets anytime and rerun the pipeline.

## 2. Installation

```bash
pip install -r requirements.txt
```

## 3. Run the ETL Pipeline

```bash
python python/etl_pipeline.py
```

Optional custom directory flags:

```bash
python python/etl_pipeline.py \
  --raw-dir data/raw \
  --processed-dir data/processed \
  --reports-dir data/reports \
  --log-file logs/etl_pipeline.log
```

## 4. Expected Outputs

After running on the four raw CSV datasets:

- Cleaned MySQL-ready datasets in `data/processed/`:
  - `cleaned_customers.csv`
  - `cleaned_accounts.csv`
  - `cleaned_branches.csv`
  - `cleaned_transactions.csv`
- Data-quality & processing reports in `data/reports/`:
  - `data_quality_report.csv`
  - `data_quality_summary.csv`
  - `processing_summary.csv`
- Execution log:
  - `logs/etl_pipeline.log`

## 5. Run Automated Tests

```bash
pytest tests/ -v
```

All tests use isolated temporary directories (`tmp_path`) so running `pytest` never modifies `data/raw/`, `data/processed/`, or `data/reports/`.

## 6. Verification Checklist (After Supplying Real Data)

1. Confirm all 4 cleaned CSV files exist in `data/processed/`.
2. Confirm all 3 report CSV files exist in `data/reports/`.
3. Inspect `data/reports/data_quality_summary.csv` to verify `valid_records + invalid_records + incomplete_records == total_records`.
4. Confirm zero duplicate primary keys in each `cleaned_*.csv`.
5. Confirm `logs/etl_pipeline.log` shows `Verified raw dataset SHA-256 hashes are unchanged.` and `ETL Pipeline completed SUCCESSFULLY.`.
6. Update documentation with the actual observed row counts and data-quality findings.
