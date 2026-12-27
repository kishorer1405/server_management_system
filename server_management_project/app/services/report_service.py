import io
import csv
from datetime import datetime, timedelta
from database.connection import execute_query

class ReportService:
    @classmethod
    def get_performance_report(cls, server_id=None, start_date=None, end_date=None, limit=500):
        query = """
            SELECT m.*, s.server_name, s.ip_address, s.environment
            FROM server_metrics m
            JOIN servers s ON m.server_id = s.id
            WHERE 1=1
        """
        params = []
        if server_id and server_id != 'All':
            query += " AND m.server_id = %s"
            params.append(server_id)
        if start_date:
            query += " AND m.recorded_at >= %s"
            params.append(f"{start_date} 00:00:00")
        if end_date:
            query += " AND m.recorded_at <= %s"
            params.append(f"{end_date} 23:59:59")

        query += " ORDER BY m.recorded_at DESC LIMIT %s"
        params.append(limit)

        return execute_query(query, tuple(params), fetchall=True) or []

    @classmethod
    def get_alert_history_report(cls, server_id=None, severity=None, status=None, start_date=None, end_date=None, limit=500):
        query = """
            SELECT a.*, s.server_name, s.ip_address, s.environment
            FROM alerts a
            JOIN servers s ON a.server_id = s.id
            WHERE 1=1
        """
        params = []
        if server_id and server_id != 'All':
            query += " AND a.server_id = %s"
            params.append(server_id)
        if severity and severity != 'All':
            query += " AND a.severity = %s"
            params.append(severity)
        if status and status != 'All':
            query += " AND a.status = %s"
            params.append(status)
        if start_date:
            query += " AND a.created_at >= %s"
            params.append(f"{start_date} 00:00:00")
        if end_date:
            query += " AND a.created_at <= %s"
            params.append(f"{end_date} 23:59:59")

        query += " ORDER BY a.created_at DESC LIMIT %s"
        params.append(limit)

        return execute_query(query, tuple(params), fetchall=True) or []

    @classmethod
    def get_incident_resolution_report(cls, server_id=None, priority=None, status=None, start_date=None, end_date=None, limit=500):
        query = """
            SELECT i.*, s.server_name, s.ip_address, s.environment,
                   u.full_name AS technician_name,
                   TIMESTAMPDIFF(MINUTE, i.created_at, i.resolved_at) AS resolution_minutes
            FROM incidents i
            JOIN servers s ON i.server_id = s.id
            LEFT JOIN users u ON i.assigned_to = u.id
            WHERE 1=1
        """
        params = []
        if server_id and server_id != 'All':
            query += " AND i.server_id = %s"
            params.append(server_id)
        if priority and priority != 'All':
            query += " AND i.priority = %s"
            params.append(priority)
        if status and status != 'All':
            query += " AND i.status = %s"
            params.append(status)
        if start_date:
            query += " AND i.created_at >= %s"
            params.append(f"{start_date} 00:00:00")
        if end_date:
            query += " AND i.created_at <= %s"
            params.append(f"{end_date} 23:59:59")

        query += " ORDER BY i.created_at DESC LIMIT %s"
        params.append(limit)

        return execute_query(query, tuple(params), fetchall=True) or []

    @classmethod
    def get_availability_report(cls):
        """
        Calculates server availability and current heartbeat status.
        """
        rows = execute_query("""
            SELECT s.*,
                   (SELECT COUNT(*) FROM alerts a WHERE a.server_id = s.id AND a.metric_type = 'AVAILABILITY') AS total_offline_events,
                   (SELECT COUNT(*) FROM alerts a WHERE a.server_id = s.id AND a.status IN ('Active', 'Acknowledged')) AS active_alerts_count,
                   (SELECT recorded_at FROM server_metrics sm WHERE sm.server_id = s.id ORDER BY recorded_at DESC LIMIT 1) AS last_metric_time
            FROM servers s
            WHERE s.is_active = 1
            ORDER BY s.health_status DESC, s.server_name ASC
        """, fetchall=True) or []
        return rows

    @classmethod
    def export_to_csv(cls, report_type, data):
        output = io.StringIO()
        writer = csv.writer(output)

        if report_type == 'performance':
            writer.writerow(['Record ID', 'Server Name', 'IP Address', 'Environment', 'CPU (%)', 'RAM (%)', 'RAM Used (MB)', 'RAM Total (MB)', 'Disk (%)', 'Disk Used (GB)', 'Disk Total (GB)', 'Uptime (Seconds)', 'Timestamp'])
            for row in data:
                writer.writerow([
                    row.get('id'),
                    row.get('server_name'),
                    row.get('ip_address'),
                    row.get('environment'),
                    f"{row.get('cpu_percent', 0):.1f}",
                    f"{row.get('ram_percent', 0):.1f}",
                    f"{row.get('ram_used_mb', 0):.1f}",
                    f"{row.get('ram_total_mb', 0):.1f}",
                    f"{row.get('disk_percent', 0):.1f}",
                    f"{row.get('disk_used_gb', 0):.1f}",
                    f"{row.get('disk_total_gb', 0):.1f}",
                    row.get('uptime_seconds'),
                    row.get('recorded_at')
                ])

        elif report_type == 'alerts':
            writer.writerow(['Alert ID', 'Server Name', 'IP Address', 'Environment', 'Metric Type', 'Current Value (%)', 'Threshold (%)', 'Severity', 'Status', 'Description', 'Created At', 'Resolved At'])
            for row in data:
                writer.writerow([
                    row.get('id'),
                    row.get('server_name'),
                    row.get('ip_address'),
                    row.get('environment'),
                    row.get('metric_type'),
                    row.get('current_value'),
                    row.get('threshold_value'),
                    row.get('severity'),
                    row.get('status'),
                    row.get('description'),
                    row.get('created_at'),
                    row.get('resolved_at') or 'N/A'
                ])

        elif report_type == 'incidents':
            writer.writerow(['Incident #', 'Server Name', 'IP Address', 'Environment', 'Category', 'Priority', 'Assigned To', 'Status', 'Short Description', 'Created At', 'Resolved At', 'Resolution Duration (Mins)', 'Resolution Notes'])
            for row in data:
                writer.writerow([
                    row.get('incident_number'),
                    row.get('server_name'),
                    row.get('ip_address'),
                    row.get('environment'),
                    row.get('category'),
                    row.get('priority'),
                    row.get('technician_name') or 'Unassigned',
                    row.get('status'),
                    row.get('short_description'),
                    row.get('created_at'),
                    row.get('resolved_at') or 'N/A',
                    row.get('resolution_minutes') if row.get('resolution_minutes') is not None else 'N/A',
                    row.get('resolution_notes') or 'N/A'
                ])

        elif report_type == 'availability':
            writer.writerow(['Server ID', 'Server Name', 'IP Address', 'OS', 'Environment', 'Health Status', 'Monitoring Status', 'Last Heartbeat', 'Offline Events', 'Active Alerts'])
            for row in data:
                writer.writerow([
                    row.get('id'),
                    row.get('server_name'),
                    row.get('ip_address'),
                    row.get('os'),
                    row.get('environment'),
                    row.get('health_status'),
                    row.get('monitoring_status'),
                    row.get('last_heartbeat') or 'Never',
                    row.get('total_offline_events', 0),
                    row.get('active_alerts_count', 0)
                ])

        return output.getvalue()
