-- =============================================================================
-- Banking Transaction Intelligence System
-- Mission 03: SQL Transaction Investigation Queries (Q01 - Q15)
-- Target Database: Banking_Transaction_System (MySQL 8.0+)
--
-- Techniques demonstrated:
--   GROUP BY, JOIN, LEFT JOIN, HAVING, CASE WHEN, Subqueries, CTEs,
--   Window Functions (LAG, SUM OVER, AVG OVER, DENSE_RANK, RANK)
-- =============================================================================

-- Q01: Total transactions performed by each account
-- Includes zero-transaction accounts via LEFT JOIN and breaks down type/status.
SELECT
    a.account_id,
    a.customer_id,
    c.customer_name,
    a.account_type,
    a.branch_name,
    a.account_status,
    COUNT(t.transaction_id) AS total_transactions,
    SUM(CASE WHEN t.transaction_type = 'Debit' THEN 1 ELSE 0 END) AS debit_count,
    SUM(CASE WHEN t.transaction_type = 'Credit' THEN 1 ELSE 0 END) AS credit_count,
    SUM(CASE WHEN t.transaction_status = 'Success' THEN 1 ELSE 0 END) AS success_count,
    SUM(CASE WHEN t.transaction_status = 'Failed' THEN 1 ELSE 0 END) AS failed_count,
    SUM(CASE WHEN t.transaction_status = 'Pending' THEN 1 ELSE 0 END) AS pending_count,
    ROUND(COALESCE(SUM(CASE WHEN t.transaction_type = 'Debit' THEN t.transaction_amount ELSE 0 END), 0), 2) AS total_debit_amount,
    ROUND(COALESCE(SUM(CASE WHEN t.transaction_type = 'Credit' THEN t.transaction_amount ELSE 0 END), 0), 2) AS total_credit_amount
FROM `Accounts` a
INNER JOIN `Customers` c ON a.customer_id = c.customer_id
LEFT JOIN `Transactions` t ON a.account_id = t.account_id
GROUP BY
    a.account_id, a.customer_id, c.customer_name,
    a.account_type, a.branch_name, a.account_status
ORDER BY total_transactions DESC, a.account_id ASC;

-- Q02: Top 10 accounts based on transaction count
-- Uses a CTE with DENSE_RANK() and JOINs to enrich with customer/branch metadata.
WITH account_activity AS (
    SELECT
        a.account_id,
        a.customer_id,
        c.customer_name,
        a.branch_name,
        a.account_type,
        a.account_status,
        COUNT(t.transaction_id) AS total_transactions,
        ROUND(SUM(t.transaction_amount), 2) AS net_transaction_amount,
        ROUND(SUM(CASE WHEN t.transaction_type = 'Debit' THEN t.transaction_amount ELSE 0 END), 2) AS total_debit_amount,
        ROUND(SUM(CASE WHEN t.transaction_type = 'Credit' THEN t.transaction_amount ELSE 0 END), 2) AS total_credit_amount,
        SUM(CASE WHEN t.transaction_status = 'Failed' THEN 1 ELSE 0 END) AS failed_transactions,
        DENSE_RANK() OVER (ORDER BY COUNT(t.transaction_id) DESC) AS activity_rank
    FROM `Accounts` a
    INNER JOIN `Customers` c ON a.customer_id = c.customer_id
    INNER JOIN `Transactions` t ON a.account_id = t.account_id
    GROUP BY
        a.account_id, a.customer_id, c.customer_name,
        a.branch_name, a.account_type, a.account_status
)
SELECT
    activity_rank,
    account_id,
    customer_id,
    customer_name,
    branch_name,
    account_type,
    account_status,
    total_transactions,
    total_debit_amount,
    total_credit_amount,
    net_transaction_amount,
    failed_transactions
FROM account_activity
ORDER BY total_transactions DESC, net_transaction_amount DESC, account_id ASC
LIMIT 10;

-- Q03: Total debit amount for each customer
-- Uses LEFT JOIN so customers with zero debit transactions are still represented.
SELECT
    c.customer_id,
    c.customer_name,
    c.city,
    c.state,
    COUNT(DISTINCT a.account_id) AS total_accounts,
    COUNT(CASE WHEN t.transaction_type = 'Debit' THEN t.transaction_id END) AS debit_transaction_count,
    ROUND(COALESCE(SUM(CASE WHEN t.transaction_type = 'Debit' THEN t.transaction_amount ELSE 0 END), 0), 2) AS total_debit_amount,
    ROUND(COALESCE(SUM(CASE WHEN t.transaction_type = 'Debit' AND t.transaction_status = 'Success' THEN t.transaction_amount ELSE 0 END), 0), 2) AS successful_debit_amount,
    ROUND(COALESCE(MAX(CASE WHEN t.transaction_type = 'Debit' THEN t.transaction_amount END), 0), 2) AS largest_debit_amount
FROM `Customers` c
LEFT JOIN `Accounts` a ON c.customer_id = a.customer_id
LEFT JOIN `Transactions` t ON a.account_id = t.account_id
GROUP BY c.customer_id, c.customer_name, c.city, c.state
ORDER BY total_debit_amount DESC, c.customer_id ASC;

-- Q04: Total credit amount for each customer
-- Separates positive credits from documented negative refund/reversal adjustments.
SELECT
    c.customer_id,
    c.customer_name,
    c.city,
    c.state,
    COUNT(DISTINCT a.account_id) AS total_accounts,
    COUNT(CASE WHEN t.transaction_type = 'Credit' THEN t.transaction_id END) AS credit_transaction_count,
    ROUND(COALESCE(SUM(CASE WHEN t.transaction_type = 'Credit' THEN t.transaction_amount ELSE 0 END), 0), 2) AS net_credit_amount,
    ROUND(COALESCE(SUM(CASE WHEN t.transaction_type = 'Credit' AND t.transaction_amount > 0 THEN t.transaction_amount ELSE 0 END), 0), 2) AS positive_credit_amount,
    ROUND(COALESCE(SUM(CASE WHEN t.transaction_type = 'Credit' AND t.transaction_amount < 0 THEN t.transaction_amount ELSE 0 END), 0), 2) AS reversal_adjustment_amount,
    ROUND(COALESCE(SUM(CASE WHEN t.transaction_type = 'Credit' AND t.transaction_status = 'Success' THEN t.transaction_amount ELSE 0 END), 0), 2) AS successful_credit_amount
FROM `Customers` c
LEFT JOIN `Accounts` a ON c.customer_id = a.customer_id
LEFT JOIN `Transactions` t ON a.account_id = t.account_id
GROUP BY c.customer_id, c.customer_name, c.city, c.state
ORDER BY net_credit_amount DESC, c.customer_id ASC;

-- Q05: Transaction activity based on payment mode
-- Uses window SUM() OVER () to calculate share of total transaction count and value.
SELECT
    t.transaction_mode,
    COUNT(*) AS total_transactions,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS transaction_share_pct,
    COUNT(DISTINCT t.account_id) AS unique_accounts,
    SUM(CASE WHEN t.transaction_type = 'Debit' THEN 1 ELSE 0 END) AS debit_count,
    SUM(CASE WHEN t.transaction_type = 'Credit' THEN 1 ELSE 0 END) AS credit_count,
    SUM(CASE WHEN t.transaction_status = 'Success' THEN 1 ELSE 0 END) AS success_count,
    SUM(CASE WHEN t.transaction_status = 'Failed' THEN 1 ELSE 0 END) AS failed_count,
    SUM(CASE WHEN t.transaction_status = 'Pending' THEN 1 ELSE 0 END) AS pending_count,
    ROUND(100.0 * SUM(CASE WHEN t.transaction_status = 'Failed' THEN 1 ELSE 0 END) / COUNT(*), 2) AS failure_rate_pct,
    ROUND(SUM(CASE WHEN t.transaction_type = 'Debit' THEN t.transaction_amount ELSE 0 END), 2) AS total_debit_amount,
    ROUND(SUM(CASE WHEN t.transaction_type = 'Credit' THEN t.transaction_amount ELSE 0 END), 2) AS total_credit_amount,
    ROUND(AVG(ABS(t.transaction_amount)), 2) AS avg_abs_transaction_amount
FROM `Transactions` t
GROUP BY t.transaction_mode
ORDER BY total_transactions DESC;

-- Q06: Branch-wise transaction activity
-- Uses LEFT JOIN from Branches to preserve branches regardless of activity level.
SELECT
    b.branch_id,
    b.branch_name,
    b.city,
    b.state,
    b.branch_manager,
    COUNT(DISTINCT a.account_id) AS total_accounts,
    COUNT(DISTINCT CASE WHEN a.account_status = 'Active' THEN a.account_id END) AS active_accounts,
    COUNT(t.transaction_id) AS total_transactions,
    SUM(CASE WHEN t.transaction_status = 'Success' THEN 1 ELSE 0 END) AS success_count,
    SUM(CASE WHEN t.transaction_status = 'Failed' THEN 1 ELSE 0 END) AS failed_count,
    SUM(CASE WHEN t.transaction_status = 'Pending' THEN 1 ELSE 0 END) AS pending_count,
    ROUND(COALESCE(SUM(CASE WHEN t.transaction_type = 'Debit' THEN t.transaction_amount ELSE 0 END), 0), 2) AS total_debit_amount,
    ROUND(COALESCE(SUM(CASE WHEN t.transaction_type = 'Credit' THEN t.transaction_amount ELSE 0 END), 0), 2) AS total_credit_amount,
    ROUND(COALESCE(SUM(ABS(t.transaction_amount)), 0), 2) AS gross_transaction_volume,
    DENSE_RANK() OVER (ORDER BY COUNT(t.transaction_id) DESC) AS branch_activity_rank
FROM `Branches` b
LEFT JOIN `Accounts` a ON b.branch_name = a.branch_name
LEFT JOIN `Transactions` t ON a.account_id = t.account_id
GROUP BY b.branch_id, b.branch_name, b.city, b.state, b.branch_manager
ORDER BY total_transactions DESC, gross_transaction_volume DESC;

-- Q07: Failed transactions by account
SELECT
    a.account_id,
    a.customer_id,
    c.customer_name,
    a.branch_name,
    a.account_status,
    COUNT(t.transaction_id) AS failed_transaction_count,
    ROUND(SUM(ABS(t.transaction_amount)), 2) AS total_failed_amount,
    ROUND(AVG(ABS(t.transaction_amount)), 2) AS avg_failed_amount,
    COUNT(DISTINCT t.transaction_date) AS distinct_failure_days,
    MIN(t.transaction_date) AS first_failed_date,
    MAX(t.transaction_date) AS latest_failed_date,
    GROUP_CONCAT(DISTINCT t.transaction_mode ORDER BY t.transaction_mode SEPARATOR ', ') AS failed_modes
FROM `Transactions` t
INNER JOIN `Accounts` a ON t.account_id = a.account_id
INNER JOIN `Customers` c ON a.customer_id = c.customer_id
WHERE t.transaction_status = 'Failed'
GROUP BY a.account_id, a.customer_id, c.customer_name, a.branch_name, a.account_status
ORDER BY failed_transaction_count DESC, total_failed_amount DESC, a.account_id ASC;

-- Q08: Accounts with unusually high daily debit amounts
-- Flags account-days where daily debit exceeds >= 100,000 OR mean + 2*STDDEV
-- across all account-days (computed via CTE + subquery).
WITH daily_debits AS (
    SELECT
        t.account_id,
        t.transaction_date,
        COUNT(*) AS debit_txn_count,
        ROUND(SUM(t.transaction_amount), 2) AS daily_debit_total,
        ROUND(MAX(t.transaction_amount), 2) AS max_single_debit
    FROM `Transactions` t
    WHERE t.transaction_type = 'Debit'
      AND t.transaction_amount > 0
    GROUP BY t.account_id, t.transaction_date
),
stats AS (
    SELECT
        ROUND(AVG(daily_debit_total), 2) AS avg_daily_debit,
        ROUND(STDDEV_SAMP(daily_debit_total), 2) AS stddev_daily_debit,
        ROUND(AVG(daily_debit_total) + (2 * STDDEV_SAMP(daily_debit_total)), 2) AS statistical_threshold
    FROM daily_debits
)
SELECT
    dd.account_id,
    a.customer_id,
    c.customer_name,
    a.branch_name,
    a.account_status,
    dd.transaction_date,
    dd.debit_txn_count,
    dd.daily_debit_total,
    dd.max_single_debit,
    s.avg_daily_debit AS portfolio_avg_daily_debit,
    s.statistical_threshold AS stat_threshold_mean_plus_2sd,
    ROUND(dd.daily_debit_total / NULLIF(s.avg_daily_debit, 0), 2) AS ratio_to_portfolio_avg,
    CASE
        WHEN dd.daily_debit_total >= 100000 AND dd.daily_debit_total >= s.statistical_threshold
            THEN 'CRITICAL: High Value & Statistical Outlier'
        WHEN dd.daily_debit_total >= 100000
            THEN 'HIGH: Daily Debit >= 100,000'
        WHEN dd.daily_debit_total >= s.statistical_threshold
            THEN 'MEDIUM: Statistical Outlier (> Mean + 2 SD)'
        ELSE 'NORMAL'
    END AS anomaly_flag
FROM daily_debits dd
CROSS JOIN stats s
INNER JOIN `Accounts` a ON dd.account_id = a.account_id
INNER JOIN `Customers` c ON a.customer_id = c.customer_id
WHERE dd.daily_debit_total >= 100000
   OR dd.daily_debit_total >= s.statistical_threshold
ORDER BY dd.daily_debit_total DESC, dd.transaction_date DESC;

-- Q09: Accounts without any transactions
-- Uses LEFT JOIN anti-join pattern to identify dormant/unused accounts.
SELECT
    a.account_id,
    a.customer_id,
    c.customer_name,
    a.branch_name,
    a.account_type,
    a.account_status,
    a.account_open_date,
    a.available_balance
FROM `Accounts` a
INNER JOIN `Customers` c ON a.customer_id = c.customer_id
LEFT JOIN `Transactions` t ON a.account_id = t.account_id
WHERE t.transaction_id IS NULL
ORDER BY a.account_open_date ASC, a.account_id ASC;

-- Q10: Daily transaction trends
-- Includes 7-day rolling transaction count using window AVG() OVER().
SELECT
    t.transaction_date,
    COUNT(*) AS total_transactions,
    COUNT(DISTINCT t.account_id) AS active_accounts,
    SUM(CASE WHEN t.transaction_type = 'Debit' THEN 1 ELSE 0 END) AS debit_count,
    SUM(CASE WHEN t.transaction_type = 'Credit' THEN 1 ELSE 0 END) AS credit_count,
    SUM(CASE WHEN t.transaction_status = 'Success' THEN 1 ELSE 0 END) AS success_count,
    SUM(CASE WHEN t.transaction_status = 'Failed' THEN 1 ELSE 0 END) AS failed_count,
    SUM(CASE WHEN t.transaction_status = 'Pending' THEN 1 ELSE 0 END) AS pending_count,
    ROUND(SUM(CASE WHEN t.transaction_type = 'Debit' THEN t.transaction_amount ELSE 0 END), 2) AS total_debit_amount,
    ROUND(SUM(CASE WHEN t.transaction_type = 'Credit' THEN t.transaction_amount ELSE 0 END), 2) AS total_credit_amount,
    ROUND(SUM(ABS(t.transaction_amount)), 2) AS gross_volume,
    ROUND(AVG(COUNT(*)) OVER (
        ORDER BY t.transaction_date
        ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
    ), 2) AS rolling_7d_avg_txn_count
FROM `Transactions` t
GROUP BY t.transaction_date
ORDER BY t.transaction_date ASC;

-- Q11: Monthly transaction trends
-- Uses a CTE and LAG() window function to calculate month-over-month growth.
WITH monthly_summary AS (
    SELECT
        DATE_FORMAT(t.transaction_date, '%Y-%m') AS txn_month,
        COUNT(*) AS total_transactions,
        COUNT(DISTINCT t.account_id) AS active_accounts,
        SUM(CASE WHEN t.transaction_type = 'Debit' THEN 1 ELSE 0 END) AS debit_count,
        SUM(CASE WHEN t.transaction_type = 'Credit' THEN 1 ELSE 0 END) AS credit_count,
        SUM(CASE WHEN t.transaction_status = 'Success' THEN 1 ELSE 0 END) AS success_count,
        SUM(CASE WHEN t.transaction_status = 'Failed' THEN 1 ELSE 0 END) AS failed_count,
        SUM(CASE WHEN t.transaction_status = 'Pending' THEN 1 ELSE 0 END) AS pending_count,
        ROUND(SUM(CASE WHEN t.transaction_type = 'Debit' THEN t.transaction_amount ELSE 0 END), 2) AS total_debit_amount,
        ROUND(SUM(CASE WHEN t.transaction_type = 'Credit' THEN t.transaction_amount ELSE 0 END), 2) AS total_credit_amount,
        ROUND(SUM(ABS(t.transaction_amount)), 2) AS gross_volume
    FROM `Transactions` t
    GROUP BY DATE_FORMAT(t.transaction_date, '%Y-%m')
)
SELECT
    txn_month,
    total_transactions,
    LAG(total_transactions) OVER (ORDER BY txn_month) AS prev_month_transactions,
    total_transactions - LAG(total_transactions) OVER (ORDER BY txn_month) AS mom_txn_change,
    ROUND(
        100.0 * (total_transactions - LAG(total_transactions) OVER (ORDER BY txn_month))
        / NULLIF(LAG(total_transactions) OVER (ORDER BY txn_month), 0),
        2
    ) AS mom_txn_change_pct,
    active_accounts,
    debit_count,
    credit_count,
    success_count,
    failed_count,
    pending_count,
    total_debit_amount,
    total_credit_amount,
    gross_volume,
    LAG(gross_volume) OVER (ORDER BY txn_month) AS prev_month_gross_volume,
    ROUND(
        100.0 * (gross_volume - LAG(gross_volume) OVER (ORDER BY txn_month))
        / NULLIF(LAG(gross_volume) OVER (ORDER BY txn_month), 0),
        2
    ) AS mom_volume_change_pct
FROM monthly_summary
ORDER BY txn_month ASC;

-- Q12: Customers with the highest transaction activity
-- Ranks customers by transaction count using CTE + RANK() and filters top tier via HAVING.
WITH customer_activity AS (
    SELECT
        c.customer_id,
        c.customer_name,
        c.city,
        c.state,
        COUNT(DISTINCT a.account_id) AS linked_accounts,
        COUNT(t.transaction_id) AS total_transactions,
        SUM(CASE WHEN t.transaction_status = 'Failed' THEN 1 ELSE 0 END) AS failed_transactions,
        ROUND(SUM(CASE WHEN t.transaction_type = 'Debit' THEN t.transaction_amount ELSE 0 END), 2) AS total_debit_amount,
        ROUND(SUM(CASE WHEN t.transaction_type = 'Credit' THEN t.transaction_amount ELSE 0 END), 2) AS total_credit_amount,
        ROUND(SUM(ABS(t.transaction_amount)), 2) AS gross_transaction_volume
    FROM `Customers` c
    INNER JOIN `Accounts` a ON c.customer_id = a.customer_id
    INNER JOIN `Transactions` t ON a.account_id = t.account_id
    GROUP BY c.customer_id, c.customer_name, c.city, c.state
    HAVING COUNT(t.transaction_id) > 0
)
SELECT
    RANK() OVER (ORDER BY total_transactions DESC, gross_transaction_volume DESC) AS activity_rank,
    customer_id,
    customer_name,
    city,
    state,
    linked_accounts,
    total_transactions,
    ROUND(100.0 * total_transactions / (SELECT COUNT(*) FROM `Transactions`), 2) AS share_of_all_txns_pct,
    failed_transactions,
    total_debit_amount,
    total_credit_amount,
    gross_transaction_volume
FROM customer_activity
ORDER BY activity_rank ASC
LIMIT 15;

-- Q13: Transactions performed in different locations
-- Compares transaction location with customer home city to surface cross-city activity.
SELECT
    COALESCE(t.transaction_location, 'Unknown / Missing') AS transaction_location,
    COUNT(*) AS total_transactions,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS location_share_pct,
    COUNT(DISTINCT t.account_id) AS unique_accounts,
    SUM(CASE WHEN t.transaction_location IS NOT NULL AND t.transaction_location = c.city THEN 1 ELSE 0 END) AS home_city_txns,
    SUM(CASE WHEN t.transaction_location IS NOT NULL AND t.transaction_location <> c.city THEN 1 ELSE 0 END) AS cross_city_txns,
    SUM(CASE WHEN t.transaction_status = 'Failed' THEN 1 ELSE 0 END) AS failed_count,
    ROUND(SUM(CASE WHEN t.transaction_type = 'Debit' THEN t.transaction_amount ELSE 0 END), 2) AS total_debit_amount,
    ROUND(SUM(CASE WHEN t.transaction_type = 'Credit' THEN t.transaction_amount ELSE 0 END), 2) AS total_credit_amount,
    ROUND(SUM(ABS(t.transaction_amount)), 2) AS gross_volume
FROM `Transactions` t
INNER JOIN `Accounts` a ON t.account_id = a.account_id
INNER JOIN `Customers` c ON a.customer_id = c.customer_id
GROUP BY COALESCE(t.transaction_location, 'Unknown / Missing')
ORDER BY total_transactions DESC;

-- Q14: Accounts with repeated failed transactions
-- Uses HAVING COUNT(*) >= 2 and risk-tier classification via CASE WHEN.
SELECT
    a.account_id,
    a.customer_id,
    c.customer_name,
    a.branch_name,
    a.account_status,
    COUNT(*) AS failed_txn_count,
    COUNT(DISTINCT t.transaction_date) AS failure_days,
    ROUND(SUM(ABS(t.transaction_amount)), 2) AS total_failed_amount,
    MIN(TIMESTAMP(t.transaction_date, t.transaction_time)) AS first_failure_at,
    MAX(TIMESTAMP(t.transaction_date, t.transaction_time)) AS latest_failure_at,
    CASE
        WHEN COUNT(*) >= 5 THEN 'CRITICAL: 5+ Failures'
        WHEN COUNT(*) >= 3 THEN 'HIGH: 3-4 Failures'
        ELSE 'MEDIUM: 2 Failures'
    END AS risk_level
FROM `Transactions` t
INNER JOIN `Accounts` a ON t.account_id = a.account_id
INNER JOIN `Customers` c ON a.customer_id = c.customer_id
WHERE t.transaction_status = 'Failed'
GROUP BY a.account_id, a.customer_id, c.customer_name, a.branch_name, a.account_status
HAVING COUNT(*) >= 2
ORDER BY failed_txn_count DESC, total_failed_amount DESC, a.account_id ASC;

-- Q15: Accounts where transaction activity has increased compared with previous month
-- Uses a CTE and LAG() partitioned by account_id to compare consecutive active months.
WITH account_monthly AS (
    SELECT
        t.account_id,
        DATE_FORMAT(t.transaction_date, '%Y-%m') AS txn_month,
        COUNT(*) AS txn_count,
        ROUND(SUM(ABS(t.transaction_amount)), 2) AS gross_volume
    FROM `Transactions` t
    GROUP BY t.account_id, DATE_FORMAT(t.transaction_date, '%Y-%m')
),
account_mom AS (
    SELECT
        am.account_id,
        am.txn_month,
        am.txn_count,
        LAG(am.txn_month) OVER (PARTITION BY am.account_id ORDER BY am.txn_month) AS prev_month,
        LAG(am.txn_count) OVER (PARTITION BY am.account_id ORDER BY am.txn_month) AS prev_month_txn_count,
        am.gross_volume,
        LAG(am.gross_volume) OVER (PARTITION BY am.account_id ORDER BY am.txn_month) AS prev_month_volume
    FROM account_monthly am
)
SELECT
    m.account_id,
    a.customer_id,
    c.customer_name,
    a.branch_name,
    a.account_status,
    m.prev_month,
    m.prev_month_txn_count,
    m.txn_month,
    m.txn_count AS current_month_txn_count,
    (m.txn_count - m.prev_month_txn_count) AS txn_count_increase,
    ROUND(100.0 * (m.txn_count - m.prev_month_txn_count) / NULLIF(m.prev_month_txn_count, 0), 2) AS pct_increase,
    m.prev_month_volume,
    m.gross_volume AS current_month_volume,
    CASE
        WHEN m.txn_count >= m.prev_month_txn_count * 2 THEN 'SURGE (>= 2x)'
        ELSE 'INCREASED'
    END AS growth_flag
FROM account_mom m
INNER JOIN `Accounts` a ON m.account_id = a.account_id
INNER JOIN `Customers` c ON a.customer_id = c.customer_id
WHERE m.prev_month_txn_count IS NOT NULL
  AND m.txn_count > m.prev_month_txn_count
ORDER BY txn_count_increase DESC, pct_increase DESC, m.account_id ASC, m.txn_month ASC;
