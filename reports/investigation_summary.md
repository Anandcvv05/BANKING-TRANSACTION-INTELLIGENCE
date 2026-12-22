# SQL Investigation Summary Report – Banking Transaction System

Generated directly from MySQL query executions against `Banking_Transaction_System`.

## 1. Portfolio Overview KPIs

| Metric | Value |
| --- | --- |
| Total Customers | 119 |
| Total Branches | 11 |
| Total Accounts | 179 |
| Total Transactions | 1523 |
| Successful Transactions | 1321 |
| Failed Transactions | 131 |
| Pending Transactions | 71 |
| Total Debit Amount | ₹20599664.44 |
| Total Credit Amount (Net) | ₹11905294.76 |
| Refund/Reversal Credit Adjustments | ₹-13321.14 |
| Accounts Without Transactions | 14 |

## 2. Top 10 Active Accounts (Q02)

| activity_rank | account_id | customer_id | customer_name | branch_name | account_type | account_status | total_transactions | total_debit_amount | total_credit_amount | net_transaction_amount | failed_transactions |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | ACC0005 | CUST0005 | Reyansh Tiwari | Andheri West | Savings | Active | 34 | 411068.98 | 38203.33 | 449272.31 | 0 |
| 2 | ACC0010 | CUST0010 | Arnav Yadav | Pune Camp | Savings | Active | 24 | 324647.89 | 714124.61 | 1038772.50 | 8 |
| 3 | ACC0031 | CUST0031 | Karthik Kulkarni | Kolkata Park Street | Savings | Active | 23 | 288346.10 | 196625.46 | 484971.56 | 2 |
| 4 | ACC0132 | CUST0013 | Pranav Sharma | Bengaluru Mg Road | Current | Active | 20 | 187033.82 | 119080.25 | 306114.07 | 2 |
| 5 | ACC0099 | CUST0099 | Nandini Malhotra | Hyderabad Banjara Hills | Current | Active | 19 | 214581.66 | 90412.59 | 304994.25 | 0 |
| 6 | ACC0070 | CUST0070 | Nandini Pillai | Ahmedabad Navrangpura | Savings | Active | 16 | 268032.09 | 95401.53 | 363433.62 | 5 |
| 6 | ACC0138 | CUST0019 | Siddharth Agarwal | Jaipur Malviya Nagar | Current | Active | 16 | 146425.91 | 161506.73 | 307932.64 | 2 |
| 6 | ACC0131 | CUST0012 | Isha Shetty | Kochi Central | Savings | Active | 16 | 126316.91 | 83887.34 | 210204.25 | 1 |
| 7 | ACC0004 | CUST0004 | Bhavna Mishra | Chennai Anna Nagar | Savings | Active | 15 | 67311.90 | 609931.99 | 677243.89 | 0 |
| 7 | ACC0100 | CUST0100 | Sai Deshmukh | Kolkata Park Street | Savings | Active | 15 | 115430.46 | 193218.74 | 308649.20 | 3 |

## 3. Branch-wise Activity (Q06)

| branch_id | branch_name | city | state | branch_manager | total_accounts | active_accounts | total_transactions | success_count | failed_count | pending_count | total_debit_amount | total_credit_amount | gross_transaction_volume | branch_activity_rank |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| BR007 | Kochi Central | Kochi | Kerala | Meera Menon | 20 | 19 | 194 | 176 | 11 | 7 | 2067195.90 | 1200605.27 | 3267801.17 | 1 |
| BR009 | Kolkata Park Street | Kolkata | West Bengal | Debashish Sen | 22 | 18 | 181 | 159 | 12 | 10 | 3581746.65 | 1413234.52 | 5003704.95 | 2 |
| BR005 | Chennai Anna Nagar | Chennai | Tamil Nadu | Lakshmi Narayanan | 18 | 16 | 169 | 138 | 20 | 11 | 2480794.75 | 2187415.94 | 4674684.17 | 3 |
| BR002 | Andheri West | Mumbai | Maharashtra | Sunita Kulkarni | 17 | 15 | 149 | 131 | 11 | 7 | 1936685.55 | 633096.30 | 2569781.85 | 4 |
| BR011 | Jaipur Malviya Nagar | Jaipur | Rajasthan | Rekha Choudhary | 15 | 14 | 148 | 126 | 14 | 8 | 1742263.21 | 2155038.24 | 3905616.91 | 5 |
| BR008 | New Delhi Connaught Place | New Delhi | Delhi | Arvind Khanna | 18 | 14 | 142 | 123 | 12 | 7 | 1905880.50 | 676114.00 | 2581994.50 | 6 |
| BR001 | Mumbai Main | Mumbai | Maharashtra | Rakesh Verma | 17 | 15 | 131 | 116 | 8 | 7 | 2235526.49 | 478418.77 | 2717074.82 | 7 |
| BR004 | Bengaluru Mg Road | Bengaluru | Karnataka | Srinivas Rao | 15 | 13 | 131 | 120 | 8 | 3 | 1572413.18 | 730383.97 | 2302797.15 | 7 |
| BR006 | Hyderabad Banjara Hills | Hyderabad | Telangana | Venkat Reddy | 15 | 12 | 106 | 91 | 10 | 5 | 1100627.06 | 696974.52 | 1797601.58 | 8 |
| BR010 | Ahmedabad Navrangpura | Ahmedabad | Gujarat | Hitesh Patel | 13 | 12 | 103 | 87 | 12 | 4 | 1222195.59 | 730703.02 | 1952898.61 | 9 |
| BR003 | Pune Camp | Pune | Maharashtra | Mahesh Deshmukh | 9 | 7 | 69 | 54 | 13 | 2 | 754335.56 | 1003310.21 | 1757645.77 | 10 |

## 4. Payment Mode Summary (Q05)

| transaction_mode | total_transactions | transaction_share_pct | unique_accounts | debit_count | credit_count | success_count | failed_count | pending_count | failure_rate_pct | total_debit_amount | total_credit_amount | avg_abs_transaction_amount |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Card | 333 | 21.86 | 143 | 218 | 115 | 296 | 23 | 14 | 6.91 | 3687888.28 | 1974010.17 | 17082.70 |
| UPI | 333 | 21.86 | 134 | 229 | 104 | 297 | 26 | 10 | 7.81 | 3743104.59 | 1733368.11 | 16445.86 |
| ATM | 301 | 19.76 | 126 | 208 | 93 | 251 | 32 | 18 | 10.63 | 3632937.46 | 1500588.96 | 17054.91 |
| IMPS | 283 | 18.58 | 121 | 182 | 101 | 241 | 28 | 14 | 9.89 | 3283332.12 | 4932547.86 | 29031.38 |
| NEFT | 273 | 17.93 | 128 | 172 | 101 | 236 | 22 | 15 | 8.06 | 6252401.99 | 1764779.66 | 29366.97 |

## 5. Repeated Failed Transactions (Q14)

| account_id | customer_id | customer_name | branch_name | account_status | failed_txn_count | failure_days | total_failed_amount | first_failure_at | latest_failure_at | risk_level |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ACC0010 | CUST0010 | Arnav Yadav | Pune Camp | Active | 8 | 5 | 238007.50 | 2026-10-07 14:10:20 | 2026-12-21 16:06:20 | CRITICAL: 5+ Failures |
| ACC0070 | CUST0070 | Nandini Pillai | Ahmedabad Navrangpura | Active | 5 | 5 | 126945.65 | 2026-10-07 07:35:03 | 2026-11-30 19:00:30 | CRITICAL: 5+ Failures |
| ACC0008 | CUST0008 | Sai Patel | Chennai Anna Nagar | Active | 4 | 4 | 79069.11 | 2026-10-02 20:33:00 | 2026-12-10 10:40:59 | HIGH: 3-4 Failures |
| ACC0039 | CUST0039 | Arjun Mukherjee | New Delhi Connaught Place | Active | 4 | 4 | 36158.39 | 2026-10-23 06:29:00 | 2026-12-01 11:20:41 | HIGH: 3-4 Failures |
| ACC0012 | CUST0012 | Isha Shetty | Bengaluru Mg Road | Active | 3 | 3 | 69413.49 | 2026-11-05 19:07:00 | 2026-12-12 08:23:00 | HIGH: 3-4 Failures |
| ACC0103 | CUST0103 | Rohan Shetty | Andheri West | Active | 3 | 3 | 60592.76 | 2026-10-25 17:22:00 | 2026-12-11 10:04:18 | HIGH: 3-4 Failures |
| ACC0112 | CUST0112 | Ritu Subramanian | Jaipur Malviya Nagar | Active | 3 | 3 | 50380.27 | 2026-10-10 10:08:07 | 2026-12-20 06:30:01 | HIGH: 3-4 Failures |
| ACC0100 | CUST0100 | Sai Deshmukh | Kolkata Park Street | Active | 3 | 3 | 28538.68 | 2026-10-24 12:04:03 | 2026-12-20 07:26:27 | HIGH: 3-4 Failures |
| ACC0035 | CUST0035 | Arjun Bhat | Chennai Anna Nagar | Active | 2 | 2 | 54315.99 | 2026-11-06 20:52:00 | 2026-11-15 11:07:41 | MEDIUM: 2 Failures |
| ACC0071 | CUST0071 | Nandini Joshi | Chennai Anna Nagar | Active | 2 | 2 | 52373.95 | 2026-10-31 21:38:00 | 2026-11-16 06:09:03 | MEDIUM: 2 Failures |
| ACC0059 | CUST0059 | Ananya Patel | Kolkata Park Street | Active | 2 | 2 | 50401.58 | 2026-10-24 08:38:13 | 2026-12-16 19:51:42 | MEDIUM: 2 Failures |
| ACC0025 | CUST0025 | Ananya Mehta | Andheri West | Active | 2 | 2 | 49848.31 | 2026-10-02 10:28:33 | 2026-11-15 18:11:00 | MEDIUM: 2 Failures |
| ACC0138 | CUST0019 | Siddharth Agarwal | Jaipur Malviya Nagar | Active | 2 | 2 | 46803.06 | 2026-11-08 10:51:00 | 2026-12-14 16:12:10 | MEDIUM: 2 Failures |
| ACC0072 | CUST0072 | Arnav Rao | Chennai Anna Nagar | Active | 2 | 2 | 43854.68 | 2026-10-28 18:46:54 | 2026-11-21 06:14:18 | MEDIUM: 2 Failures |
| ACC0006 | CUST0006 | Gayatri Reddy | Kolkata Park Street | Active | 2 | 2 | 41999.69 | 2026-10-07 21:01:47 | 2026-11-08 06:04:00 | MEDIUM: 2 Failures |

## 6. Month-over-Month Transaction Trends (Q11)

| txn_month | total_transactions | prev_month_transactions | mom_txn_change | mom_txn_change_pct | active_accounts | debit_count | credit_count | success_count | failed_count | pending_count | total_debit_amount | total_credit_amount | gross_volume | prev_month_gross_volume | mom_volume_change_pct |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-10 | 573 |  |  |  | 143 | 379 | 194 | 501 | 48 | 24 | 6404439.27 | 3350678.34 | 9755117.61 |  |  |
| 2026-11 | 511 | 573 | -62 | -10.82 | 145 | 327 | 184 | 435 | 48 | 28 | 5715085.32 | 3416759.92 | 9131845.24 | 9755117.61 | -6.39 |
| 2026-12 | 439 | 511 | -72 | -14.09 | 153 | 303 | 136 | 385 | 35 | 19 | 8480139.85 | 5137856.50 | 13644638.63 | 9131845.24 | 49.42 |

## 7. Unusually High Daily Debit Accounts (Q08 – Top 15)

| account_id | customer_id | customer_name | branch_name | account_status | transaction_date | debit_txn_count | daily_debit_total | max_single_debit | portfolio_avg_daily_debit | stat_threshold_mean_plus_2sd | ratio_to_portfolio_avg | anomaly_flag |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ACC0001 | CUST0001 | Aditi Krishnan | Kolkata Park Street | Active | 2026-12-18 | 2 | 1487055.79 | 759848.54 | 22031.73 | 139900.61 | 67.50 | CRITICAL: High Value & Statistical Outlier |
| ACC0007 | CUST0007 | Shreya Tiwari | Chennai Anna Nagar | Active | 2026-12-18 | 1 | 702177.61 | 702177.61 | 22031.73 | 139900.61 | 31.87 | CRITICAL: High Value & Statistical Outlier |
| ACC0009 | CUST0009 | Aarav Verma | Mumbai Main | Active | 2026-12-18 | 1 | 593520.78 | 593520.78 | 22031.73 | 139900.61 | 26.94 | CRITICAL: High Value & Statistical Outlier |
| ACC0003 | CUST0003 | Sai Pillai | New Delhi Connaught Place | Active | 2026-12-18 | 1 | 350625.43 | 350625.43 | 22031.73 | 139900.61 | 15.91 | CRITICAL: High Value & Statistical Outlier |
| ACC0005 | CUST0005 | Reyansh Tiwari | Andheri West | Active | 2026-12-18 | 1 | 201144.03 | 201144.03 | 22031.73 | 139900.61 | 9.13 | CRITICAL: High Value & Statistical Outlier |
| ACC0010 | CUST0010 | Arnav Yadav | Pune Camp | Active | 2026-12-21 | 4 | 194000.00 | 48500.00 | 22031.73 | 139900.61 | 8.81 | CRITICAL: High Value & Statistical Outlier |
| ACC0005 | CUST0005 | Reyansh Tiwari | Andheri West | Active | 2026-12-20 | 25 | 121730.55 | 8667.90 | 22031.73 | 139900.61 | 5.53 | HIGH: Daily Debit >= 100,000 |

## 8. Executed Query Catalog

| Query ID | Title | Rows Returned | Export File |
| --- | --- | --- | --- |
| Q01 | Total transactions performed by each account | 179 | `sql_results/q01_account_transaction_summary.csv` |
| Q02 | Top 10 accounts based on transaction count | 10 | `sql_results/q02_top_10_accounts.csv` |
| Q03 | Total debit amount for each customer | 119 | `sql_results/q03_customer_debit.csv` |
| Q04 | Total credit amount for each customer | 119 | `sql_results/q04_customer_credit.csv` |
| Q05 | Transaction activity based on payment mode | 5 | `sql_results/q05_payment_mode_activity.csv` |
| Q06 | Branch-wise transaction activity | 11 | `sql_results/q06_branch_analysis.csv` |
| Q07 | Failed transactions by account | 86 | `sql_results/q07_failed_transactions_by_account.csv` |
| Q08 | Accounts with unusually high daily debit amounts | 7 | `sql_results/q08_high_daily_debit_accounts.csv` |
| Q09 | Accounts without any transactions | 14 | `sql_results/q09_accounts_without_transactions.csv` |
| Q10 | Daily transaction trends | 83 | `sql_results/q10_daily_transaction_trends.csv` |
| Q11 | Monthly transaction trends | 3 | `sql_results/q11_monthly_transaction_trends.csv` |
| Q12 | Customers with the highest transaction activity | 15 | `sql_results/q12_top_active_customers.csv` |
| Q13 | Transactions performed in different locations | 12 | `sql_results/q13_location_analysis.csv` |
| Q14 | Accounts with repeated failed transactions | 28 | `sql_results/q14_repeated_failed_transactions.csv` |
| Q15 | Accounts where transaction activity has increased compared with previous month | 86 | `sql_results/q15_mom_increasing_accounts.csv` |
