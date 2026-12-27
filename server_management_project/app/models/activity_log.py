from datetime import datetime
from database.connection import execute_query

class ActivityLog:
    @staticmethod
    def log(user_id, action, details=None, ip_address=None):
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        execute_query("""
            INSERT INTO activity_logs (user_id, action, details, ip_address, created_at)
            VALUES (%s, %s, %s, %s, %s)
        """, (user_id, action, details, ip_address, now), commit=True)

    @staticmethod
    def get_recent(limit=50):
        return execute_query("""
            SELECT a.*, u.username, u.full_name, u.role
            FROM activity_logs a
            LEFT JOIN users u ON a.user_id = u.id
            ORDER BY a.created_at DESC
            LIMIT %s
        """, (limit,), fetchall=True) or []
