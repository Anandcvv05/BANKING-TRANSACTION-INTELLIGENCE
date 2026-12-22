"""Read-only MySQL database connection helpers using SQLAlchemy.

Connects to Member 2's `Banking_Transaction_System` schema using strictly
read-only credentials (`bti_detector_ro`) loaded from environment variables.
Supports both `mysql-connector-python` and `PyMySQL` drivers automatically.
"""

from __future__ import annotations

import importlib.util
import logging
from urllib.parse import quote_plus

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from . import config

logger = logging.getLogger(__name__)


def _module_available(module_name: str) -> bool:
    """Safely check whether a Python module or submodule is importable."""
    try:
        return importlib.util.find_spec(module_name) is not None
    except ModuleNotFoundError:
        return False


def _select_sqlalchemy_driver(preferred: str = "auto") -> str:
    """Select an available MySQL DBAPI driver for SQLAlchemy."""
    pref = (preferred or "auto").strip().lower()
    has_mysqlconnector = _module_available("mysql.connector")
    has_pymysql = _module_available("pymysql")

    if pref == "mysqlconnector":
        if not has_mysqlconnector:
            raise ImportError(
                "DB_DRIVER=mysqlconnector requested, but mysql-connector-python is not installed."
            )
        return "mysql+mysqlconnector"
    if pref == "pymysql":
        if not has_pymysql:
            raise ImportError("DB_DRIVER=pymysql requested, but PyMySQL is not installed.")
        return "mysql+pymysql"

    if has_mysqlconnector:
        return "mysql+mysqlconnector"
    if has_pymysql:
        return "mysql+pymysql"
    raise ImportError(
        "No MySQL driver installed. Install `mysql-connector-python` or `PyMySQL`."
    )


def get_readonly_engine(
    host: str | None = None,
    port: int | None = None,
    database: str | None = None,
    user: str | None = None,
    password: str | None = None,
    driver: str | None = None,
) -> Engine:
    """Build a read-only SQLAlchemy Engine for `Banking_Transaction_System`.

    Never uses administrator (`root`) credentials and never hardcodes passwords.
    """
    db_host = host or config.DB_HOST
    db_port = port or config.DB_PORT
    db_name = database or config.DB_NAME
    db_user = user or config.DB_READONLY_USER
    db_password = password if password is not None else config.DB_READONLY_PASSWORD

    if not db_password:
        raise ValueError(
            "Missing DB_READONLY_PASSWORD environment variable. "
            "Copy .env.example to .env and configure bti_detector_ro credentials."
        )

    sa_driver = _select_sqlalchemy_driver(driver or config.DB_DRIVER)
    encoded_user = quote_plus(db_user)
    encoded_pw = quote_plus(db_password)
    url = f"{sa_driver}://{encoded_user}:{encoded_pw}@{db_host}:{db_port}/{db_name}?charset=utf8mb4"

    logger.debug("Creating read-only SQLAlchemy engine (%s) for %s@%s:%s/%s", sa_driver, db_user, db_host, db_port, db_name)
    return create_engine(
        url,
        pool_pre_ping=True,
        connect_args={"connect_timeout": 5},
        future=True,
    )


def test_readonly_connection(engine: Engine | None = None) -> dict:
    """Verify read-only connectivity and inspect server metadata & table counts."""
    created_engine = False
    try:
        if engine is None:
            engine = get_readonly_engine()
            created_engine = True
        with engine.connect() as conn:
            row = conn.execute(
                text("SELECT VERSION(), CURRENT_USER(), DATABASE()")
            ).fetchone()
            return {
                "status": "CONNECTED",
                "mysql_version": row[0],
                "current_user": row[1],
                "database": row[2],
            }
    except (ValueError, ImportError, SQLAlchemyError, OSError) as exc:
        return {
            "status": "FAILED",
            "error": str(exc),
        }
    finally:
        if created_engine and engine is not None:
            engine.dispose()


def get_mysql_setup_instructions() -> str:
    """Return clear instructions for configuring MySQL read-only access."""
    return (
        "MySQL read-only connection failed. To connect to Member 2's database:\n"
        "  1. Ensure MySQL Server 8.0+ is running on DB_HOST:DB_PORT (default 127.0.0.1:3306).\n"
        "  2. Copy `.env.example` to `.env` in the repository root.\n"
        "  3. Set DB_HOST, DB_PORT, DB_NAME=Banking_Transaction_System, "
        "DB_READONLY_USER=bti_detector_ro, and the matching DB_READONLY_PASSWORD.\n"
        "  4. If setting up a new local MySQL instance, run Member 2's loader and "
        "`python member_2_sql/setup_readonly_user.py`.\n"
        "  5. For offline verification against Member 1's untouched cleaned CSVs, run:\n"
        "     python -m member_3_detection.main --source csv"
    )
