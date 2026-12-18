import os
from dotenv import load_dotenv
import mysql.connector

load_dotenv()

def get_connection():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", ""),
        database=os.getenv("DB_NAME", "campusconnect_ai"),
        autocommit=False,
    )

def query_db(sql, params=None, fetch="all", commit=False):
    conn = cursor = None
    try:
        conn = get_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(sql, params or ())
        result = cursor.fetchone() if fetch == "one" else (
            cursor.fetchall() if fetch == "all" else cursor.lastrowid
        )
        if commit:
            conn.commit()
        return result
    except Exception:
        if conn:
            conn.rollback()
        raise
    finally:
        if cursor:
            cursor.close()
        if conn and conn.is_connected():
            conn.close()

def execute_db(sql, params=None):
    return query_db(sql, params, fetch="none", commit=True)
