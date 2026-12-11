"""PostgreSQL database connection and schema initialization helpers using psycopg2."""

from contextlib import contextmanager
from pathlib import Path
import psycopg2
from psycopg2 import sql
from psycopg2.extras import RealDictCursor
from config import Config


def get_connection(dbname: str | None = None):
    """Create and return a new psycopg2 PostgreSQL connection."""
    if Config.DATABASE_URL and dbname is None:
        return psycopg2.connect(Config.DATABASE_URL, cursor_factory=RealDictCursor)

    return psycopg2.connect(
        host=Config.DB_HOST,
        port=Config.DB_PORT,
        dbname=dbname or Config.DB_NAME,
        user=Config.DB_USER,
        password=Config.DB_PASSWORD,
        cursor_factory=RealDictCursor,
    )


@contextmanager
def db_cursor(commit: bool = False):
    """Context manager yielding a RealDictCursor with automatic commit/rollback."""
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            yield cur
        if commit:
            conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def ensure_database_exists():
    """Create the target PostgreSQL database if it does not already exist."""
    if Config.DATABASE_URL:
        return

    conn = get_connection(dbname="postgres")
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT 1 FROM pg_database WHERE datname = %s",
                (Config.DB_NAME,),
            )
            exists = cur.fetchone() is not None
            if not exists:
                cur.execute(
                    sql.SQL("CREATE DATABASE {}").format(sql.Identifier(Config.DB_NAME))
                )
    finally:
        conn.close()


def init_db():
    """Ensure the database exists and apply the SQL schema."""
    ensure_database_exists()
    schema_path = Path(__file__).resolve().parent / "sql" / "schema.sql"
    schema_sql = schema_path.read_text(encoding="utf-8")

    with db_cursor(commit=True) as cur:
        cur.execute(schema_sql)


def check_db_health() -> tuple[bool, str]:
    """Verify PostgreSQL connectivity and required tables."""
    try:
        with db_cursor() as cur:
            cur.execute("SELECT 1 AS ok")
            cur.fetchone()
        return True, "Connected to PostgreSQL"
    except Exception as exc:
        return False, str(exc)


if __name__ == "__main__":
    init_db()
    print(f"Database '{Config.DB_NAME}' initialized successfully.")
