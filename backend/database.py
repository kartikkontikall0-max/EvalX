import threading
from contextlib import contextmanager
import mysql.connector
from mysql.connector import pooling
from config import Config

_pool_lock = threading.Lock()
_connection_pool = None


def _get_pool():
    global _connection_pool
    if _connection_pool is None:
        with _pool_lock:
            if _connection_pool is None:
                _connection_pool = pooling.MySQLConnectionPool(
                    pool_name="ai_evaluator_pool",
                    pool_size=max(1, min(Config.DB_POOL_SIZE, 32)),
                    pool_reset_session=True,
                    host=Config.DB_HOST,
                    user=Config.DB_USER,
                    password=Config.DB_PASSWORD,
                    database=Config.DB_NAME,
                    port=Config.DB_PORT,
                    connection_timeout=Config.DB_CONNECT_TIMEOUT,
                    charset="utf8mb4",
                    use_unicode=True,
                )
    return _connection_pool


def reset_pool():
    global _connection_pool
    with _pool_lock:
        _connection_pool = None


def get_connection():
    """Return a pooled MySQL connection (falls back to direct connect if pool init fails)."""
    try:
        return _get_pool().get_connection()
    except pooling.PoolError:
        return mysql.connector.connect(
            host=Config.DB_HOST,
            user=Config.DB_USER,
            password=Config.DB_PASSWORD,
            database=Config.DB_NAME,
            port=Config.DB_PORT,
            connection_timeout=Config.DB_CONNECT_TIMEOUT,
            charset="utf8mb4",
            use_unicode=True,
        )


@contextmanager
def db_cursor(dictionary=True, commit=False):
    """Context manager yielding (conn, cursor) with safe cleanup and rollback."""
    conn = get_connection()
    cursor = conn.cursor(dictionary=dictionary)
    try:
        yield conn, cursor
        if commit:
            conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()
