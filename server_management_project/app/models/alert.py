from datetime import datetime
from database.connection import execute_query

class Alert:
    def __init__(self, id, server_id, metric_type, current_value, threshold_value,
                 severity, status='Active', description='', created_at=None, resolved_at=None,
                 server_name=None, ip_address=None):
        self.id = id
        self.server_id = server_id
        self.metric_type = metric_type
        self.current_value = float(current_value) if current_value is not None else None
        self.threshold_value = float(threshold_value) if threshold_value is not None else None
        self.severity = severity
        self.status = status
        self.description = description
        self.created_at = created_at
        self.resolved_at = resolved_at
        self.server_name = server_name
        self.ip_address = ip_address

    @staticmethod
    def from_row(row):
        if not row:
            return None
        return Alert(
            id=row['id'],
            server_id=row['server_id'],
            metric_type=row['metric_type'],
            current_value=row.get('current_value'),
            threshold_value=row.get('threshold_value'),
            severity=row['severity'],
            status=row.get('status', 'Active'),
            description=row.get('description', ''),
            created_at=row.get('created_at'),
            resolved_at=row.get('resolved_at'),
            server_name=row.get('server_name'),
            ip_address=row.get('ip_address')
        )

    @classmethod
    def get_by_id(cls, alert_id):
        row = execute_query("""
            SELECT a.*, s.server_name, s.ip_address
            FROM alerts a
            JOIN servers s ON a.server_id = s.id
            WHERE a.id = %s
        """, (alert_id,), fetchone=True)
        return cls.from_row(row)

    @classmethod
    def get_active_alert(cls, server_id, metric_type):
        """
        Retrieves the current open (Active or Acknowledged) alert for a given server and metric.
        Used for alert deduplication and state tracking.
        """
        row = execute_query("""
            SELECT a.*, s.server_name, s.ip_address
            FROM alerts a
            JOIN servers s ON a.server_id = s.id
            WHERE a.server_id = %s AND a.metric_type = %s AND a.status IN ('Active', 'Acknowledged')
            ORDER BY a.created_at DESC
            LIMIT 1
        """, (server_id, metric_type), fetchone=True)
        return cls.from_row(row)

    @classmethod
    def create(cls, server_id, metric_type, current_value, threshold_value, severity, description):
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        alert_id = execute_query("""
            INSERT INTO alerts (server_id, metric_type, current_value, threshold_value, severity, status, description, created_at)
            VALUES (%s, %s, %s, %s, %s, 'Active', %s, %s)
        """, (server_id, metric_type, current_value, threshold_value, severity, description, now), commit=True)
        return cls.get_by_id(alert_id)

    @classmethod
    def update_active_alert(cls, alert_id, current_value, threshold_value, severity, description):
        """
        Updates an existing active alert (deduplication or severity escalation).
        """
        execute_query("""
            UPDATE alerts
            SET current_value = %s, threshold_value = %s, severity = %s, description = %s
            WHERE id = %s
        """, (current_value, threshold_value, severity, description, alert_id), commit=True)
        return cls.get_by_id(alert_id)

    @classmethod
    def resolve_alert(cls, alert_id):
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        execute_query("""
            UPDATE alerts
            SET status = 'Resolved', resolved_at = %s
            WHERE id = %s
        """, (now, alert_id), commit=True)
        return cls.get_by_id(alert_id)

    @classmethod
    def resolve_active_alerts_for_metric(cls, server_id, metric_type):
        """
        Resolves any active alerts for a server when metrics return to normal (Recovery event).
        """
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        execute_query("""
            UPDATE alerts
            SET status = 'Resolved', resolved_at = %s
            WHERE server_id = %s AND metric_type = %s AND status IN ('Active', 'Acknowledged')
        """, (now, server_id, metric_type), commit=True)

    @classmethod
    def acknowledge_alert(cls, alert_id):
        execute_query("""
            UPDATE alerts
            SET status = 'Acknowledged'
            WHERE id = %s AND status = 'Active'
        """, (alert_id,), commit=True)
        return cls.get_by_id(alert_id)

    @classmethod
    def get_all(cls, status=None, severity=None, server_id=None, limit=100):
        query = """
            SELECT a.*, s.server_name, s.ip_address, s.environment
            FROM alerts a
            JOIN servers s ON a.server_id = s.id
            WHERE 1=1
        """
        params = []
        if status and status != 'All':
            query += " AND a.status = %s"
            params.append(status)
        if severity and severity != 'All':
            query += " AND a.severity = %s"
            params.append(severity)
        if server_id and server_id != 'All':
            query += " AND a.server_id = %s"
            params.append(server_id)

        query += " ORDER BY a.created_at DESC LIMIT %s"
        params.append(limit)

        rows = execute_query(query, tuple(params), fetchall=True) or []
        return [cls.from_row(r) for r in rows]

    @classmethod
    def get_counts(cls):
        row = execute_query("""
            SELECT 
                SUM(CASE WHEN severity = 'Warning' AND status = 'Active' THEN 1 ELSE 0 END) AS active_warnings,
                SUM(CASE WHEN severity = 'Critical' AND status = 'Active' THEN 1 ELSE 0 END) AS active_critical,
                SUM(CASE WHEN status = 'Active' THEN 1 ELSE 0 END) AS total_active,
                SUM(CASE WHEN status = 'Acknowledged' THEN 1 ELSE 0 END) AS total_acknowledged,
                SUM(CASE WHEN status = 'Resolved' THEN 1 ELSE 0 END) AS total_resolved,
                COUNT(*) AS total_alerts
            FROM alerts
        """, fetchone=True) or {}
        return {
            'active_warnings': int(row.get('active_warnings') or 0),
            'active_critical': int(row.get('active_critical') or 0),
            'total_active': int(row.get('total_active') or 0),
            'total_acknowledged': int(row.get('total_acknowledged') or 0),
            'total_resolved': int(row.get('total_resolved') or 0),
            'total_alerts': int(row.get('total_alerts') or 0)
        }
