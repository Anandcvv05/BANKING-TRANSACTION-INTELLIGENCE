# Database Verification Report

- **Database:** `Banking_Transaction_System`
- **Verified At (UTC):** 2026-12-22 05:12:59 UTC
- **Result:** 12 PASSED / 0 FAILED (12 checks)

| Check | Status | Details |
| --- | --- | --- |
| Database Connection | PASS | Connected to banking_transaction_system on MySQL 8.0.46 as root@localhost |
| Core & Support Tables Exist | PASS | Core OK=['Customers', 'Branches', 'Accounts', 'Transactions'], Support OK=['load_rejected_records', 'load_audit_log'] |
| Integration View Exists | PASS | vw_transaction_investigation present |
| Primary Keys Configured | PASS | Detected PKs: {'accounts': 'account_id', 'branches': 'branch_id', 'customers': 'customer_id', 'load_audit_log': 'log_id', 'load_rejected_records': 'rejection_id', 'transactions': 'transaction_id'} |
| Foreign Keys & Zero Orphans | PASS | FKs=['accounts.branch_name->branches.branch_name', 'accounts.customer_id->customers.customer_id', 'transactions.account_id->accounts.account_id']; orphans(acc->cust=0, acc->br=0, txn->acc=0) |
| CHECK Constraints Defined | PASS | 6 CHECK constraints: ['chk_accounts_status', 'chk_accounts_type', 'chk_txn_amount_nonzero', 'chk_txn_mode', 'chk_txn_status', 'chk_txn_type'] |
| Duplicate transaction_id Blocked | PASS | PK rejected duplicate insert for TXN000001 |
| Record Count Reconciliation | PASS | Customers: db=119, csv=119, rej_log=0; Branches: db=11, csv=11, rej_log=0; Accounts: db=179, csv=179, rej_log=0; Transactions: db=1523, csv=1523, rej_log=0 |
| SQL Investigation Queries (Q01-Q15) | PASS | All 15 queries executed successfully |
| Member 3 Integration View Verification | PASS | rows=1523/1523, null_account_status=0, missing_cols=[] |
| CHECK Constraint Enforcement | PASS | MySQL rejected invalid transaction_type (errno 3819) |
| Member 3 Read-Only Access | PASS | User bti_detector_ro read 1523 rows from view; DELETE denied=True |
