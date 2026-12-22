# Data Quality Validation & Classification Documentation

## 1. Classification Framework

Every record in all four datasets is assigned exactly one classification using strict precedence (`INVALID > INCOMPLETE > VALID`):

| Classification | Meaning | Included in `cleaned_*.csv`? |
|---|---|---|
| `VALID` | All mandatory fields present, valid syntax/domain values, valid unique primary key, valid foreign key references, and acceptable numeric values (may still carry non-blocking investigation alerts such as high-value, potential reversal, or inactive-account activity). | **Yes** |
| `INCOMPLETE` | Missing one or more mandatory fields or null foreign key reference, with no corrupt/invalid syntax or integrity conflict detected. | **No** (logged in DQ report) |
| `INVALID` | Structural, integrity, or domain violation: missing/conflicting PK, excluded exact duplicate copy, broken FK reference, malformed email/phone/date/time/amount, invalid enum value, zero amount, or ambiguous negative amount. | **No** (logged in DQ report) |

## 2. Dataset-Specific Validation Rules

### Customers (`customers.csv`)
- **Primary Key:** `customer_id` must be present and unique (exact vs conflicting duplicates differentiated).
- **Mandatory Text:** `customer_name`, `city`, `state` must be non-blank (standardized to title case).
- **Email:** Lowercased, trimmed, checked against RFC-like email regex.
- **Phone Number:** Normalized (`10`-digit Indian format, `+91...`, or valid `7–15` digit international format); malformed values flagged `INVALID`, missing flagged `INCOMPLETE`.
- **Registration Date:** Parsed into ISO `YYYY-MM-DD`; invalid dates flagged `INVALID`.

### Branches (`branches.csv`)
- **Primary Key:** `branch_id` must be present and unique.
- **Mandatory Text:** `branch_name`, `city`, `state`, `branch_manager` checked for completeness and standardized to title case.

### Accounts (`accounts.csv`)
- **Primary Key:** `account_id` must be present and unique.
- **Customer Reference:** `customer_id` must exist in Customers (`MISSING_CUSTOMER_REFERENCE` if unmatched; NOT silently deleted).
- **Branch Reference:** `branch_name` (case-insensitive normalized match) checked against Branch Master; `branch_id` also validated if present.
- **Account Type:** Allowed domain `{Savings, Current}` (maps common variants like `SB`, `CA`, `saving`).
- **Account Status:** Allowed domain `{Active, Inactive, Blocked}` (maps variants like `open`, `dormant`, `frozen`).
- **Account Open Date:** Parsed into `YYYY-MM-DD`.
- **Available Balance:** Parsed numerically (handles `₹`, `Rs.`, `INR`, commas, parentheses); negative balance on `Current` logged as `LOW` overdraft review alert, negative balance on non-current logged as `MEDIUM` review alert (retained as `VALID`).

### Transactions (`transactions.csv`)
- **Primary Key:** `transaction_id` must be present and unique.
- **Account Reference:** `account_id` must exist in Accounts (`MISSING_ACCOUNT_REFERENCE` if unmatched; preserved in raw and DQ report).
- **Inactive/Blocked Account Alert:** Transactions referencing `Inactive` or `Blocked` accounts are tagged `INACTIVE_OR_BLOCKED_ACCOUNT_TXN` (`HIGH`) and retained for Mission 04 Rule R06 investigation.
- **Date & Time:** Standardized to `YYYY-MM-DD` and `HH:MM:SS` (handles ISO, DMY, text months, 12-hour AM/PM, compact times).
- **Transaction Type:** Allowed `{Credit, Debit}` (maps `CR`, `DR`, `deposit`, `withdrawal`).
- **Transaction Mode:** Allowed `{UPI, ATM, NEFT, IMPS, Card}` (maps `debit card`, `credit card`, `pos`).
- **Transaction Status:** Allowed `{Success, Failed, Pending}` (maps `successful`, `completed`, `declined`, `in progress`); `Failed` and `Pending` are retained with `INFO` notice for investigation queries.
- **Optional Fields:** Missing `merchant_name` or `transaction_location` logged as `MISSING_OPTIONAL_VALUE` (`LOW`) without rejecting the transaction.

## 3. Duplicate Handling Strategy (Hackathon Incident 01)

| Case | Detection Logic | Action | Classification |
|---|---|---|---|
| **Exact Duplicate** | Same PK and identical normalized non-PK columns | First occurrence retained (`EXACT_DUPLICATE_SOURCE`, `INFO`); subsequent copies excluded (`EXACT_DUPLICATE`, `MEDIUM`) | First: `VALID`; Copies: `INVALID` |
| **Conflicting Duplicate ID** | Same PK with differing values in one or more columns | Differing columns listed; **all** conflicting occurrences quarantined (`CONFLICTING_DUPLICATE_ID`, `CRITICAL`) | `INVALID` |
| **Potential Legitimate Repeat** | Distinct PKs sharing identical account, date, time, amount, type, and merchant | Retained and flagged (`POTENTIAL_LEGITIMATE_DUPLICATE`, `LOW`) for double-charge/velocity review | `VALID` |

## 4. Missing References Handling (Hackathon Incident 02)

Records with missing or unmatched foreign keys are **never silently deleted**:
- Unmatched `account_id` in `transactions.csv` -> logged as `MISSING_ACCOUNT_REFERENCE` (`HIGH`), excluded from MySQL FK-constrained `cleaned_transactions.csv` pending reconciliation.
- Unmatched `customer_id` in `accounts.csv` -> logged as `MISSING_CUSTOMER_REFERENCE` (`HIGH`), excluded pending reconciliation.
- Unmatched `branch_name` (or `branch_id`) in `accounts.csv` -> logged as `MISSING_BRANCH_REFERENCE` (`HIGH`), excluded pending branch standardization.

## 5. Amount Validation Logic (Hackathon Incident 03)

| Condition | Detection | Classification | Action |
|---|---|---|---|
| `amount < 0` **with** refund/reversal keyword (`refund`, `reversal`, `reversed`, `chargeback`, `cashback`, `return`) | `POTENTIAL_REVERSAL_AMOUNT` (`MEDIUM`) | `VALID` | Retained for reversal verification |
| `amount < 0` **without** reversal context | `AMBIGUOUS_NEGATIVE_AMOUNT` (`HIGH`) | `INVALID` | Quarantined for manual review |
| `amount == 0` | `ZERO_TRANSACTION_AMOUNT` (`MEDIUM`) | `INVALID` | Quarantined for review |
| `amount > 100,000.00` | `HIGH_VALUE_TRANSACTION` (`MEDIUM`) | `VALID` | Retained as Rule R01 investigation alert |
| `amount > Q3 + 3 * IQR` (when `>= 20` positive rows) | `STATISTICAL_OUTLIER_AMOUNT` (`LOW`) | `VALID` | Retained for historical anomaly review |
| Non-numeric amount | `INVALID_AMOUNT_FORMAT` (`HIGH`) | `INVALID` | Quarantined for correction |

## 6. Severity Levels

- `CRITICAL` — Missing primary key or conflicting duplicate `transaction_id` requiring immediate reconciliation.
- `HIGH` — Broken FK reference, invalid email/date/time/type/mode/status, ambiguous negative amount, or transaction on inactive/blocked account.
- `MEDIUM` — Missing mandatory field, exact duplicate exclusion, zero amount, potential reversal, high-value alert, or negative non-current balance.
- `LOW` — Missing optional field, statistical outlier, potential legitimate repeat, or current-account overdraft review.
- `INFO` — Non-blocking audit notes (retained first copy of exact duplicate, `Failed`/`Pending` status awareness).
