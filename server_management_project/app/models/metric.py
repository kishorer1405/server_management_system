from datetime import datetime
from database.connection import execute_query

class ServerMetric:
    def __init__(self, id, server_id, cpu_percent, ram_percent, ram_total_mb,
                 ram_used_mb, ram_free_mb, disk_percent, disk_total_gb,
                 disk_used_gb, disk_free_gb, uptime_seconds, recorded_at):
        self.id = id
        self.server_id = server_id
        self.cpu_percent = cpu_percent
        self.ram_percent = ram_percent
        self.ram_total_mb = ram_total_mb
        self.ram_used_mb = ram_used_mb
        self.ram_free_mb = ram_free_mb
        self.disk_percent = disk_percent
        self.disk_total_gb = disk_total_gb
        self.disk_used_gb = disk_used_gb
        self.disk_free_gb = disk_free_gb
        self.uptime_seconds = uptime_seconds
        self.recorded_at = recorded_at

    @staticmethod
    def from_row(row):
        if not row:
            return None
        return ServerMetric(
            id=row['id'],
            server_id=row['server_id'],
            cpu_percent=float(row['cpu_percent']),
            ram_percent=float(row['ram_percent']),
            ram_total_mb=float(row['ram_total_mb']),
            ram_used_mb=float(row['ram_used_mb']),
            ram_free_mb=float(row['ram_free_mb']),
            disk_percent=float(row['disk_percent']),
            disk_total_gb=float(row['disk_total_gb']),
            disk_used_gb=float(row['disk_used_gb']),
            disk_free_gb=float(row['disk_free_gb']),
            uptime_seconds=int(row['uptime_seconds']),
            recorded_at=row['recorded_at']
        )

    @classmethod
    def save(cls, server_id, cpu_percent, ram_percent, ram_total_mb, ram_used_mb, ram_free_mb,
             disk_percent, disk_total_gb, disk_used_gb, disk_free_gb, uptime_seconds, recorded_at=None):
        if not recorded_at:
            recorded_at = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

        metric_id = execute_query("""
            INSERT INTO server_metrics (
                server_id, cpu_percent, ram_percent, ram_total_mb, ram_used_mb, ram_free_mb,
                disk_percent, disk_total_gb, disk_used_gb, disk_free_gb, uptime_seconds, recorded_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            server_id, float(cpu_percent), float(ram_percent), float(ram_total_mb),
            float(ram_used_mb), float(ram_free_mb), float(disk_percent),
            float(disk_total_gb), float(disk_used_gb), float(disk_free_gb),
            int(uptime_seconds), recorded_at
        ), commit=True)
        return metric_id

    @classmethod
    def get_latest_for_server(cls, server_id):
        row = execute_query("""
            SELECT * FROM server_metrics
            WHERE server_id = %s
            ORDER BY recorded_at DESC, id DESC
            LIMIT 1
        """, (server_id,), fetchone=True)
        return cls.from_row(row)

    @classmethod
    def get_history_for_server(cls, server_id, limit=30):
        rows = execute_query("""
            SELECT * FROM server_metrics
            WHERE server_id = %s
            ORDER BY recorded_at DESC, id DESC
            LIMIT %s
        """, (server_id, limit), fetchall=True)
        return [cls.from_row(r) for r in rows] if rows else []

    def to_dict(self):
        return {
            'id': self.id,
            'server_id': self.server_id,
            'cpu_percent': self.cpu_percent,
            'ram_percent': self.ram_percent,
            'ram_total_mb': self.ram_total_mb,
            'ram_used_mb': self.ram_used_mb,
            'ram_free_mb': self.ram_free_mb,
            'disk_percent': self.disk_percent,
            'disk_total_gb': self.disk_total_gb,
            'disk_used_gb': self.disk_used_gb,
            'disk_free_gb': self.disk_free_gb,
            'uptime_seconds': self.uptime_seconds,
            'recorded_at': self.recorded_at.strftime('%Y-%m-%d %H:%M:%S') if hasattr(self.recorded_at, 'strftime') else str(self.recorded_at)
        }
