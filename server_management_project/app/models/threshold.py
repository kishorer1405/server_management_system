from datetime import datetime
from database.connection import execute_query

class Threshold:
    def __init__(self, id, server_id, metric_type, warning_value, critical_value, updated_by=None, updated_at=None):
        self.id = id
        self.server_id = server_id
        self.metric_type = metric_type
        self.warning_value = float(warning_value)
        self.critical_value = float(critical_value)
        self.updated_by = updated_by
        self.updated_at = updated_at

    @staticmethod
    def from_row(row):
        if not row:
            return None
        return Threshold(
            id=row['id'],
            server_id=row['server_id'],
            metric_type=row['metric_type'],
            warning_value=row['warning_value'],
            critical_value=row['critical_value'],
            updated_by=row.get('updated_by'),
            updated_at=row.get('updated_at')
        )

    @classmethod
    def get_global_thresholds(cls):
        """
        Returns a dictionary of global thresholds for CPU, RAM, and DISK.
        Defaults to standard ITSM values if missing.
        """
        rows = execute_query(
            "SELECT * FROM thresholds WHERE server_id IS NULL",
            fetchall=True
        ) or []

        defaults = {
            'CPU': {'warning': 70.0, 'critical': 90.0},
            'RAM': {'warning': 75.0, 'critical': 90.0},
            'DISK': {'warning': 80.0, 'critical': 95.0}
        }

        for r in rows:
            mtype = r['metric_type']
            defaults[mtype] = {
                'warning': float(r['warning_value']),
                'critical': float(r['critical_value']),
                'updated_at': r.get('updated_at')
            }

        return defaults

    @classmethod
    def get_effective_thresholds(cls, server_id):
        """
        Returns effective thresholds for a given server, overriding global defaults
        with server-specific thresholds where defined.
        """
        global_thresh = cls.get_global_thresholds()

        if not server_id:
            return global_thresh

        server_rows = execute_query(
            "SELECT * FROM thresholds WHERE server_id = %s",
            (server_id,),
            fetchall=True
        ) or []

        effective = dict(global_thresh)
        for r in server_rows:
            mtype = r['metric_type']
            effective[mtype] = {
                'warning': float(r['warning_value']),
                'critical': float(r['critical_value']),
                'is_custom': True,
                'updated_at': r.get('updated_at')
            }

        return effective

    @classmethod
    def save_global_threshold(cls, metric_type, warning_val, critical_val, user_id=None):
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        row = execute_query(
            "SELECT id FROM thresholds WHERE server_id IS NULL AND metric_type = %s",
            (metric_type,),
            fetchone=True
        )
        if row:
            execute_query("""
                UPDATE thresholds
                SET warning_value = %s, critical_value = %s, updated_by = %s, updated_at = %s
                WHERE id = %s
            """, (warning_val, critical_val, user_id, now, row['id']), commit=True)
        else:
            execute_query("""
                INSERT INTO thresholds (server_id, metric_type, warning_value, critical_value, updated_by, updated_at)
                VALUES (NULL, %s, %s, %s, %s, %s)
            """, (metric_type, warning_val, critical_val, user_id, now), commit=True)

    @classmethod
    def save_server_threshold(cls, server_id, metric_type, warning_val, critical_val, user_id=None):
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        row = execute_query(
            "SELECT id FROM thresholds WHERE server_id = %s AND metric_type = %s",
            (server_id, metric_type),
            fetchone=True
        )
        if row:
            execute_query("""
                UPDATE thresholds
                SET warning_value = %s, critical_value = %s, updated_by = %s, updated_at = %s
                WHERE id = %s
            """, (warning_val, critical_val, user_id, now, row['id']), commit=True)
        else:
            execute_query("""
                INSERT INTO thresholds (server_id, metric_type, warning_value, critical_value, updated_by, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (server_id, metric_type, warning_val, critical_val, user_id, now), commit=True)

    @classmethod
    def delete_server_threshold(cls, server_id, metric_type):
        execute_query(
            "DELETE FROM thresholds WHERE server_id = %s AND metric_type = %s",
            (server_id, metric_type),
            commit=True
        )

    @classmethod
    def get_all_server_overrides(cls):
        rows = execute_query("""
            SELECT t.*, s.server_name, s.ip_address, s.environment, u.full_name AS updated_by_name
            FROM thresholds t
            JOIN servers s ON t.server_id = s.id
            LEFT JOIN users u ON t.updated_by = u.id
            ORDER BY s.server_name ASC, t.metric_type ASC
        """, fetchall=True) or []
        return rows
