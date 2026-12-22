# Banking Transaction Intelligence System

**Model Hackathon – Day 02 (22-12-2026) | Team A**  
*An end-to-end Banking Transaction Monitoring, SQL Investigation, Suspicious Activity Detection, and Power BI Analytics Platform.*

---

## 1. The Incident – Problem Statement

A private bank observed a surge in unusual transaction activities across customer accounts, along with reporting discrepancies between its operations systems and database records:
- Unusually high-value transactions occurring on certain accounts.
- Multiple rapid transactions within very short time windows.
- Repeated failed transactions followed quickly by successful transactions.
- Transactions executed on `Inactive` or `Blocked` accounts.
- Inconsistent branch, customer, and transaction records (duplicate transaction IDs, missing foreign-key references, negative/invalid amounts, and mixed date/time formats).
- Mismatches between banking system reports and database counts.

**Objective:** Build a complete **Banking Transaction Intelligence System** that ingests and cleans raw banking datasets, loads them into a normalized MySQL database, runs 15 SQL investigation queries, detects suspicious patterns using 7 configurable rules (R01–R07), and surfaces actionable alerts in an interactive Power BI dashboard.

> **Note:** Flagged transactions are **investigation alerts**, not confirmed fraud.

---

## 2. Team A – Members & Responsibilities

| Member | Name | HCL ID | College ID | Role | Mission |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Member 1** | **CVV ANAND** | `HCLTFP2297504` | `23BTRCL176` | Python ETL & Data Quality Engineer | Mission 01 |
| **Member 2** | **Mukkamalla Lokeshwar Reddy** | `HCLTFP2283087` | `23BTRCL217` | MySQL Database & SQL Analyst | Mission 02 & 03 |
| **Member 3** | **Vempalli Jabivulla** | `HCLTFP2316135` | `23BTRCL237` | Suspicious Activity Detection Engineer | Mission 04 |
| **Member 4** | **Tanya Singh** | `HCLTFP2268483` | `23BTRCL087` | Power BI Dashboard & Reporting Engineer | Mission 05 |

---

## 3. End-to-End Architecture

```mermaid
flowchart TD
    A["Raw CSVs (data/raw/)"] --> B["Member 1: Python ETL & Data Quality (python/etl_pipeline.py)"]
    B --> C["Cleaned CSVs (datasets/cleaned/ & data/processed/) + DQ Reports"]
    C --> D["Member 2: MySQL Banking_Transaction_System (4 Tables, Indexes, 15 SQL Queries)"]
    C --> E["Member 3: Suspicious Activity Detection Engine (Rules R01–R07, Risk Scoring)"]
    C --> F["Member 4: Power BI Monitoring Dashboard (2 Pages, 7 DAX Measures, 4 Slicers)"]
    D --> F
    E --> F
```

```text
Raw CSVs (data/raw/)
   │
   ▼  [Member 1: Python ETL & Data Quality]
Cleaned CSVs (datasets/cleaned/ & data/processed/) + Data Quality Reports
   │
   ├──► [Member 2: MySQL Banking_Transaction_System]
   │       └── 4 Normalized Tables + Indexes + 15 SQL Investigation Queries (sql_results/)
   │
   ├──► [Member 3: Suspicious Activity Detection Engine (R01–R07)]
   │       └── Alert Scoring, Deduplication & Risk Classification (member_3_detection/output/)
   │
   └──► [Member 4: Power BI Banking Monitoring Dashboard]
           └── 2 Interactive Pages, 7 DAX Measures, 4 Synced Slicers (dashboard/)
```

---

## 4. What We Solved – Module Breakdown

### Member 1 – Python ETL & Data Quality (`python/`, `datasets/cleaned/`, `data/`)
**Lead:** CVV ANAND  
- **Ingestion & Profiling:** Encoding-safe CSV loading (`utf-8-sig`, `utf-8`, `cp1252`, `latin-1`) with SHA-256 raw data immutability checks.
- **Duplicate & Integrity Handling:** Distinguished exact duplicates vs. conflicting IDs; flagged unmatched `customer_id`, `account_id`, and `branch_name` references without silently dropping audit trails.
- **Standardization & Validation:** Normalized dates (`YYYY-MM-DD`), times (`HH:MM:SS`), and amounts (`%.2f`); separated refund/reversal candidates from invalid negative amounts; tagged records `VALID`, `INVALID`, or `INCOMPLETE`.

| Dataset | Total Raw | Valid (Cleaned) | Invalid | Incomplete | Duplicates Excluded |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `customers` | 134 | 119 | 12 | 3 | 5 |
| `branches` | 15 | 11 | 3 | 1 | 3 |
| `accounts` | 196 | 179 | 15 | 2 | 5 |
| `transactions` | 1,578 | 1,523 | 48 | 7 | 13 |
| **Total** | **1,923** | **1,832** | **78** | **13** | **26** |

---

### Member 2 – MySQL Database & SQL Investigation (`member_2_sql/`, `sql_results/`, `reports/`)
**Lead:** Mukkamalla Lokeshwar Reddy  
- **Schema Design:** Created `Banking_Transaction_System` with 4 normalized tables (`Customers`, `Branches`, `Accounts`, `Transactions`), primary/foreign keys, `NOT NULL`, `UNIQUE`, and `CHECK` constraints, plus performance indexes.
- **Idempotent Loading & Verification:** Built Python-MySQL loaders (`load_data.py`, `verify_database.py`) and a read-only user setup for downstream analytics.
- **15 SQL Investigation Queries:** Executed and exported all 15 queries (`sql_results/q01_*.csv` – `q15_*.csv`), covering top 10 accounts, customer debit/credit totals, branch activity, payment mode breakdown, failed transactions, accounts with zero transactions, daily/monthly trends, repeated failures, and month-over-month activity growth.

**Verified Portfolio KPIs (`reports/investigation_kpis.csv`):**
- **Total Transactions:** `1,523` (`Success`: `1,321` | `Failed`: `131` | `Pending`: `71`)
- **Total Debit Amount:** `₹20,599,664.44` | **Total Credit Amount:** `₹11,905,294.76`
- **Accounts Without Transactions:** `14`

---

### Member 3 – Suspicious Activity Detection Engine (`member_3_detection/`)
**Lead:** Vempalli Jabivulla  
- Implemented all **7 detection rules (R01–R07)** with rule-level deduplication, clear audit explanations (`reason_for_flagging`), and automated `pytest` coverage (`member_3_detection/tests/`):

| Rule | Condition | Weight | Alerts Triggered |
| :--- | :--- | ---: | ---: |
| **R01** | High-value transaction (`amount > ₹1,00,000`) | 2 | 12 |
| **R02** | `>= 2` transactions by same account within 10 minutes | 2 | 48 |
| **R03** | `> 10` transactions by same account in one calendar day | 2 | 25 |
| **R04** | Consecutive transactions `> 100 km` apart within 60 minutes | 3 | 11 |
| **R05** | `>= 3` failed transactions followed by a success within 60 minutes | 3 | 4 |
| **R06** | Transactions on `Inactive` or `Blocked` accounts | 5 | 18 |
| **R07** | Daily debit `> prior_mean + (3 × prior_std)` (min 3 prior debit days) | 3 | 33 |

- **Risk Classification:** Scored unique flagged transactions into **Low Risk (1–2 pts: 19)**, **Medium Risk (3–4 pts: 49)**, and **High Risk (5+ pts: 36)** across **104 unique flagged transactions** (`151` total rule alerts) and **55 flagged accounts**.

---

### Member 4 – Power BI Monitoring Dashboard (`dashboard/`)
**Lead:** Tanya Singh  
- **Data Model:** Connected Power BI Desktop to Member 1's cleaned datasets and Member 3's risk outputs across **8 tables** with **7 clean active relationships** (preventing double-counting between `104` unique flagged transactions and `151` rule-level alerts).
- **DAX Measures:** `Total Transactions`, `Total Debit Amount`, `Total Credit Amount`, `Failed Transactions`, `Suspicious Transactions`, `Total Rule Alerts`, and `Flagged Accounts`.
- **Dashboard Pages:**
  1. **Page 1 – `Transaction Overview`:** 5 KPI cards, Daily Transaction Trend (Line), Monthly Transaction Trend (Area), Top 10 Active Accounts (Bar), Transaction Mode Analysis (Donut), and Branch-wise Activity (Bar).
  2. **Page 2 – `Suspicious Activity & Risk`:** Risk Category Distribution (Donut), Alerts by Rule R01–R07 (Bar), Top Risky Accounts (sorted table), and Flagged Transactions Evidence Ledger (with `reason_for_flagging`).
- **Interactive Slicers (Synced across both pages):** Date Range (`transaction_date`), Branch (`branch_name`), Transaction Mode (`transaction_mode`), and Risk Category (`risk_category`).
- **Deliverables:**
  - [banking_monitoring_dashboard.pbix](dashboard/banking_monitoring_dashboard.pbix)
  - [Transaction Overview.png](dashboard/Transaction%20Overview.png)
  - [Suspicious Activity & Risk.png](dashboard/Suspicious%20Activity%20&%20Risk.png)

---

## 5. Repository Structure

```text
BANKING-TRANSACTION-INTELLIGENCE/
├── dashboard/                  # Member 4: Power BI .pbix & dashboard screenshots
├── data/
│   ├── raw/                    # Original read-only CSVs
│   ├── processed/              # Cleaned CSVs (Member 1)
│   └── reports/                # Data quality & processing summaries
├── datasets/cleaned/           # Canonical cleaned CSVs for SQL, Detection & Power BI
├── documentation/              # Data dictionary, ETL & DQ documentation
├── member_2_sql/               # Member 2: MySQL schema, loader & 15 SQL queries
├── member_3_detection/         # Member 3: Detection engine (R01–R07), outputs & tests
├── python/                     # Member 1: Modular Python ETL & validation pipeline
├── reports/                    # SQL KPI & database verification reports
├── screenshots/                # Execution screenshots
├── sql_results/                # Exported CSV results for all 15 SQL queries
├── tests/                      # ETL unit tests
├── MEMBER_4_HANDOVER.md        # Member 3 -> Member 4 Power BI integration guide
└── README.md                   # Complete Team A project documentation
```

---

## 6. How to Run

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Run Member 1 ETL Pipeline & Tests
python python/etl_pipeline.py
pytest tests/ -v

# 3. Run Member 2 MySQL Setup & 15 SQL Investigation Queries (requires MySQL & .env)
python member_2_sql/load_data.py
python member_2_sql/execute_queries.py

# 4. Run Member 3 Suspicious Activity Detection Engine & Tests
python -m member_3_detection.main --source auto
pytest member_3_detection/tests/ -v

# 5. Open Member 4 Power BI Dashboard
# Open dashboard/banking_monitoring_dashboard.pbix in Power BI Desktop and click Refresh
```
