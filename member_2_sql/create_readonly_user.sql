-- =============================================================================
-- Banking Transaction Intelligence System
-- Member 3 Handover: Read-Only Database User Setup (TEMPLATE)
--
-- IMPORTANT:
--   Replace <STRONG_READONLY_PASSWORD> before running manually, OR let a DBA
--   provision the user via environment variables. NEVER commit real passwords.
--   Do NOT share administrator/root credentials with Member 3.
-- =============================================================================

CREATE USER IF NOT EXISTS 'bti_detector_ro'@'localhost'
    IDENTIFIED BY '<STRONG_READONLY_PASSWORD>';

CREATE USER IF NOT EXISTS 'bti_detector_ro'@'127.0.0.1'
    IDENTIFIED BY '<STRONG_READONLY_PASSWORD>';

-- Grant SELECT-only permissions strictly on required tables & integration view
GRANT SELECT ON `Banking_Transaction_System`.`Customers`                    TO 'bti_detector_ro'@'localhost', 'bti_detector_ro'@'127.0.0.1';
GRANT SELECT ON `Banking_Transaction_System`.`Branches`                     TO 'bti_detector_ro'@'localhost', 'bti_detector_ro'@'127.0.0.1';
GRANT SELECT ON `Banking_Transaction_System`.`Accounts`                     TO 'bti_detector_ro'@'localhost', 'bti_detector_ro'@'127.0.0.1';
GRANT SELECT ON `Banking_Transaction_System`.`Transactions`                 TO 'bti_detector_ro'@'localhost', 'bti_detector_ro'@'127.0.0.1';
GRANT SELECT ON `Banking_Transaction_System`.`vw_transaction_investigation` TO 'bti_detector_ro'@'localhost', 'bti_detector_ro'@'127.0.0.1';

FLUSH PRIVILEGES;

-- Verify privileges
SHOW GRANTS FOR 'bti_detector_ro'@'localhost';
