import os
import sys
import logging
from contextlib import contextmanager

# Ensure project root is in path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import mysql.connector
from config import Config

logger = logging.getLogger(__name__)

class Database:
    @classmethod
    def get_connection(cls):
        """
        Creates and returns a fresh, highly reliable connection to MySQL.
        Compatible with MySQL 5.1+ up to 8.x.
        """
        return mysql.connector.connect(
            host=Config.DB_HOST,
            port=Config.DB_PORT,
            user=Config.DB_USER,
            password=Config.DB_PASSWORD,
            database=Config.DB_NAME,
            charset=Config.DB_CHARSET,
            collation="utf8_general_ci"
        )

@contextmanager
def get_db_cursor(commit=False, dictionary=True):
    """
    Context manager providing a database cursor.
    Auto-commits if commit=True and no exception occurs.
    Rolls back on error and closes both cursor and connection safely.
    """
    conn = Database.get_connection()
    cursor = conn.cursor(dictionary=dictionary)
    try:
        yield cursor
        if commit:
            conn.commit()
    except Exception as e:
        conn.rollback()
        logger.error(f"Database query error: {e}")
        raise e
    finally:
        cursor.close()
        conn.close()

def execute_query(query, params=None, fetchone=False, fetchall=False, commit=False):
    """
    Helper function to execute SQL queries safely with parameterized inputs.
    """
    with get_db_cursor(commit=commit, dictionary=True) as cursor:
        cursor.execute(query, params or ())
        if commit:
            return cursor.lastrowid
        if fetchone:
            return cursor.fetchone()
        if fetchall:
            return cursor.fetchall()
        return None
