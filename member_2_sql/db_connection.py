"""Reusable MySQL database connection helpers (mysql-connector & SQLAlchemy)."""

from urllib.parse import quote_plus
import mysql.connector
from mysql.connector import Error as MySQLError
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from config import DB_HOST, DB_NAME, DB_PASSWORD, DB_PORT, DB_READONLY_PASSWORD, DB_READONLY_USER, DB_USER, get_db_config


def get_mysql_connection(include_database: bool = True, readonly: bool = False):
    """Create and return a mysql-connector-python connection."""
    cfg = get_db_config(include_database=include_database, readonly=readonly)
    if not cfg["password"]:
        key_name = "DB_READONLY_PASSWORD" if readonly else "DB_PASSWORD"
        raise ValueError(
            f"Missing {key_name}. Copy .env.example to .env and configure your MySQL credentials."
        )
    return mysql.connector.connect(**cfg)


def get_sqlalchemy_engine(readonly: bool = False) -> Engine:
    """Create and return a SQLAlchemy engine backed by mysql-connector-python."""
    user = DB_READONLY_USER if readonly else DB_USER
    password = DB_READONLY_PASSWORD if readonly else DB_PASSWORD
    if not password:
        key_name = "DB_READONLY_PASSWORD" if readonly else "DB_PASSWORD"
        raise ValueError(
            f"Missing {key_name}. Copy .env.example to .env and configure your MySQL credentials."
        )
    encoded_user = quote_plus(user)
    encoded_pw = quote_plus(password)
    url = f"mysql+mysqlconnector://{encoded_user}:{encoded_pw}@{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4"
    return create_engine(url, pool_pre_ping=True, future=True)


def execute_sql_script(connection, sql_path) -> int:
    """Execute a multi-statement SQL script safely and return statement count."""
    sql_text = sql_path.read_text(encoding="utf-8")
    statements = []
    buffer = []
    for line in sql_text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("--"):
            continue
        buffer.append(line)
        if stripped.endswith(";"):
            stmt = "\n".join(buffer).strip()
            if stmt.endswith(";"):
                stmt = stmt[:-1].strip()
            if stmt:
                statements.append(stmt)
            buffer = []
    if buffer:
        tail = "\n".join(buffer).strip().rstrip(";").strip()
        if tail:
            statements.append(tail)

    cursor = connection.cursor()
    try:
        for stmt in statements:
            cursor.execute(stmt)
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
    return len(statements)


def test_connection(include_database: bool = False, readonly: bool = False) -> dict:
    """Test MySQL connectivity and return server metadata."""
    conn = None
    try:
        conn = get_mysql_connection(include_database=include_database, readonly=readonly)
        cursor = conn.cursor()
        cursor.execute("SELECT VERSION(), CURRENT_USER(), DATABASE()")
        version, current_user, current_db = cursor.fetchone()
        cursor.close()
        return {
            "status": "CONNECTED",
            "mysql_version": version,
            "current_user": current_user,
            "database": current_db,
        }
    except MySQLError as exc:
        return {"status": "FAILED", "error": str(exc)}
    finally:
        if conn and conn.is_connected():
            conn.close()


if __name__ == "__main__":
    result = test_connection(include_database=False)
    print("MySQL Connection Test:", result)
    if result["status"] != "CONNECTED":
        raise SystemExit(1)
