-- =============================================================================
-- Banking Transaction Intelligence System
-- Mission 02: Table Definitions, Constraints, Indexes, Staging & Integration View
-- Compatible with: MySQL 8.0+ (InnoDB)
--
-- Schema is derived strictly from Member 1's actual cleaned CSV datasets:
--   - cleaned_customers.csv    (7 columns)
--   - cleaned_branches.csv     (5 columns)
--   - cleaned_accounts.csv     (7 columns; links to Branches via branch_name)
--   - cleaned_transactions.csv (10 columns; 6 negative refund/reversal credits)
-- =============================================================================

USE `Banking_Transaction_System`;

-- -----------------------------------------------------------------------------
-- 1. Customers Table
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `Customers` (
    `customer_id`       VARCHAR(32)  NOT NULL,
    `customer_name`     VARCHAR(150) NOT NULL,
    `email`             VARCHAR(150) NOT NULL,
    `phone_number`      VARCHAR(20)  NULL,
    `city`              VARCHAR(100) NOT NULL,
    `state`             VARCHAR(100) NOT NULL,
    `registration_date` DATE         NOT NULL,
    `created_at`        TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT `pk_customers` PRIMARY KEY (`customer_id`),
    CONSTRAINT `uq_customers_email` UNIQUE (`email`),
    CONSTRAINT `uq_customers_phone` UNIQUE (`phone_number`),
    INDEX `idx_customers_city_state` (`city`, `state`),
    INDEX `idx_customers_reg_date` (`registration_date`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------------------------
-- 2. Branches Table
-- Note: branch_name carries a UNIQUE constraint because Member 1's
--       cleaned_accounts.csv references Branches via branch_name (not branch_id).
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `Branches` (
    `branch_id`      VARCHAR(32)  NOT NULL,
    `branch_name`    VARCHAR(150) NOT NULL,
    `city`           VARCHAR(100) NOT NULL,
    `state`          VARCHAR(100) NOT NULL,
    `branch_manager` VARCHAR(150) NOT NULL,
    `created_at`     TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT `pk_branches` PRIMARY KEY (`branch_id`),
    CONSTRAINT `uq_branches_name` UNIQUE (`branch_name`),
    INDEX `idx_branches_city_state` (`city`, `state`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------------------------
-- 3. Accounts Table
-- Relationships:
--   - customer_id -> Customers(customer_id)
--   - branch_name -> Branches(branch_name)
-- Note: available_balance permits negative values to preserve 3 documented
--       overdraft/adjustment accounts (ACC0006, ACC0018, ACC0025).
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `Accounts` (
    `account_id`        VARCHAR(32)    NOT NULL,
    `customer_id`       VARCHAR(32)    NOT NULL,
    `account_type`      VARCHAR(20)    NOT NULL,
    `branch_name`       VARCHAR(150)   NOT NULL,
    `account_open_date` DATE           NOT NULL,
    `account_status`    VARCHAR(20)    NOT NULL,
    `available_balance` DECIMAL(15,2)  NOT NULL,
    `created_at`        TIMESTAMP      NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT `pk_accounts` PRIMARY KEY (`account_id`),
    CONSTRAINT `fk_accounts_customer`
        FOREIGN KEY (`customer_id`) REFERENCES `Customers` (`customer_id`)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT `fk_accounts_branch_name`
        FOREIGN KEY (`branch_name`) REFERENCES `Branches` (`branch_name`)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT `chk_accounts_type`
        CHECK (`account_type` IN ('Savings', 'Current')),
    CONSTRAINT `chk_accounts_status`
        CHECK (`account_status` IN ('Active', 'Inactive', 'Blocked')),

    INDEX `idx_accounts_customer` (`customer_id`),
    INDEX `idx_accounts_branch_name` (`branch_name`),
    INDEX `idx_accounts_status` (`account_status`),
    INDEX `idx_accounts_type` (`account_type`),
    INDEX `idx_accounts_open_date` (`account_open_date`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------------------------
-- 4. Transactions Table
-- Relationship:
--   - account_id -> Accounts(account_id)
-- Note: transaction_amount <> 0 (rather than > 0) preserves 6 documented
--       refund/reversal/cashback Credit transactions (TXN001525-TXN001530)
--       that carry negative values in Member 1's cleaned dataset.
--       merchant_name and transaction_location allow NULL because 5 valid
--       rapid-UPI rows (TXN001562-TXN001566) omit one optional field.
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `Transactions` (
    `transaction_id`       VARCHAR(32)    NOT NULL,
    `account_id`           VARCHAR(32)    NOT NULL,
    `transaction_date`     DATE           NOT NULL,
    `transaction_time`     TIME           NOT NULL,
    `transaction_type`     VARCHAR(20)    NOT NULL,
    `transaction_amount`   DECIMAL(15,2)  NOT NULL,
    `transaction_mode`     VARCHAR(20)    NOT NULL,
    `merchant_name`        VARCHAR(200)   NULL,
    `transaction_location` VARCHAR(150)   NULL,
    `transaction_status`   VARCHAR(20)    NOT NULL,
    `created_at`           TIMESTAMP      NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT `pk_transactions` PRIMARY KEY (`transaction_id`),
    CONSTRAINT `fk_transactions_account`
        FOREIGN KEY (`account_id`) REFERENCES `Accounts` (`account_id`)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT `chk_txn_type`
        CHECK (`transaction_type` IN ('Credit', 'Debit')),
    CONSTRAINT `chk_txn_mode`
        CHECK (`transaction_mode` IN ('UPI', 'ATM', 'NEFT', 'IMPS', 'Card')),
    CONSTRAINT `chk_txn_status`
        CHECK (`transaction_status` IN ('Success', 'Failed', 'Pending')),
    CONSTRAINT `chk_txn_amount_nonzero`
        CHECK (`transaction_amount` <> 0),

    INDEX `idx_txn_account_date` (`account_id`, `transaction_date`),
    INDEX `idx_txn_date_time` (`transaction_date`, `transaction_time`),
    INDEX `idx_txn_status` (`transaction_status`),
    INDEX `idx_txn_type_date` (`transaction_type`, `transaction_date`),
    INDEX `idx_txn_mode` (`transaction_mode`),
    INDEX `idx_txn_location` (`transaction_location`),
    INDEX `idx_txn_account_status` (`account_id`, `transaction_status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------------------------
-- 5. Rejected Records Staging / Quarantine Table
-- Ensures records failing PK, UNIQUE, FK, NOT NULL, CHECK, or format validation
-- are never silently discarded.
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `load_rejected_records` (
    `rejection_id`       BIGINT AUTO_INCREMENT NOT NULL,
    `run_id`             VARCHAR(64)           NOT NULL,
    `dataset_name`       VARCHAR(50)           NOT NULL,
    `source_row_number`  INT                   NOT NULL,
    `record_id`          VARCHAR(64)           NULL,
    `rejection_category` VARCHAR(50)           NOT NULL,
    `rejection_reason`   TEXT                  NOT NULL,
    `raw_record_json`    JSON                  NOT NULL,
    `rejected_at`        TIMESTAMP             NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT `pk_load_rejected_records` PRIMARY KEY (`rejection_id`),
    INDEX `idx_rej_run_id` (`run_id`),
    INDEX `idx_rej_dataset` (`dataset_name`),
    INDEX `idx_rej_category` (`rejection_category`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------------------------
-- 6. Loading Audit Log Table
-- Tracks every ETL load execution and dataset-level summary counts.
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `load_audit_log` (
    `log_id`                 BIGINT AUTO_INCREMENT NOT NULL,
    `run_id`                 VARCHAR(64)           NOT NULL,
    `dataset_name`           VARCHAR(50)           NOT NULL,
    `source_record_count`    INT                   NOT NULL,
    `inserted_records`       INT                   NOT NULL,
    `rejected_records`       INT                   NOT NULL,
    `duplicate_records`      INT                   NOT NULL,
    `already_loaded_records` INT                   NOT NULL DEFAULT 0,
    `loading_status`         VARCHAR(30)           NOT NULL,
    `notes`                  TEXT                  NULL,
    `executed_at`            TIMESTAMP             NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT `pk_load_audit_log` PRIMARY KEY (`log_id`),
    INDEX `idx_audit_run_id` (`run_id`),
    INDEX `idx_audit_dataset` (`dataset_name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- -----------------------------------------------------------------------------
-- 7. Member 3 Integration View: vw_transaction_investigation
-- Joins Transactions, Accounts, Customers, and Branches so the Suspicious
-- Activity Detection Engine (Rules R01-R07) can query all required fields
-- directly without rebuilding or modifying source tables.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW `vw_transaction_investigation` AS
SELECT
    t.`transaction_id`,
    t.`account_id`,
    t.`transaction_date`,
    t.`transaction_time`,
    TIMESTAMP(t.`transaction_date`, t.`transaction_time`) AS `transaction_timestamp`,
    t.`transaction_type`,
    t.`transaction_amount`,
    t.`transaction_mode`,
    t.`merchant_name`,
    t.`transaction_location`,
    t.`transaction_status`,
    a.`account_type`,
    a.`account_status`,
    a.`account_open_date`,
    a.`available_balance`,
    c.`customer_id`,
    c.`customer_name`,
    c.`city`  AS `customer_city`,
    c.`state` AS `customer_state`,
    b.`branch_id`,
    b.`branch_name`,
    b.`city`  AS `branch_city`,
    b.`state` AS `branch_state`
FROM `Transactions` t
LEFT JOIN `Accounts`  a ON t.`account_id`  = a.`account_id`
LEFT JOIN `Customers` c ON a.`customer_id` = c.`customer_id`
LEFT JOIN `Branches`  b ON a.`branch_name` = b.`branch_name`;
