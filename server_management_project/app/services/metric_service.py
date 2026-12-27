import logging
from datetime import datetime
from app.models.server import Server
from app.models.metric import ServerMetric

logger = logging.getLogger(__name__)

class MetricService:
    @classmethod
    def ingest_agent_metrics(cls, token, payload):
        """
        Validates token and payload from a monitoring agent, stores timeseries metric,
        and updates server heartbeat and health status.
        """
        if not token:
            return False, "Missing authentication token.", 401

        server = Server.get_by_token(token)
        if not server:
            return False, "Invalid monitoring agent token.", 401

        if not server.is_active or server.monitoring_status == 'Inactive':
            return False, f"Server '{server.server_name}' monitoring is deactivated.", 403

        # Validate required payload fields
        required_fields = [
            'cpu_percent', 'ram_percent', 'ram_total_mb', 'ram_used_mb',
            'ram_free_mb', 'disk_percent', 'disk_total_gb', 'disk_used_gb',
            'disk_free_gb', 'uptime_seconds'
        ]

        for field in required_fields:
            if field not in payload:
                return False, f"Missing required metric field: '{field}'", 400

        try:
            cpu_percent = max(0.0, min(100.0, float(payload['cpu_percent'])))
            ram_percent = max(0.0, min(100.0, float(payload['ram_percent'])))
            ram_total_mb = max(0.0, float(payload['ram_total_mb']))
            ram_used_mb = max(0.0, float(payload['ram_used_mb']))
            ram_free_mb = max(0.0, float(payload['ram_free_mb']))
            disk_percent = max(0.0, min(100.0, float(payload['disk_percent'])))
            disk_total_gb = max(0.0, float(payload['disk_total_gb']))
            disk_used_gb = max(0.0, float(payload['disk_used_gb']))
            disk_free_gb = max(0.0, float(payload['disk_free_gb']))
            uptime_seconds = max(0, int(payload['uptime_seconds']))
        except (ValueError, TypeError) as e:
            return False, f"Invalid numeric metric data format: {e}", 400

        recorded_at = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

        # Persist metric to MySQL
        metric_id = ServerMetric.save(
            server_id=server.id,
            cpu_percent=cpu_percent,
            ram_percent=ram_percent,
            ram_total_mb=ram_total_mb,
            ram_used_mb=ram_used_mb,
            ram_free_mb=ram_free_mb,
            disk_percent=disk_percent,
            disk_total_gb=disk_total_gb,
            disk_used_gb=disk_used_gb,
            disk_free_gb=disk_free_gb,
            uptime_seconds=uptime_seconds,
            recorded_at=recorded_at
        )

        # Update server last heartbeat
        Server.update_heartbeat(server.id)

        # Evaluate against thresholds, generate deduplicated alerts or recovery events
        from app.services.alert_service import AlertService
        alerts_triggered = AlertService.evaluate_metrics(
            server=server,
            cpu_percent=cpu_percent,
            ram_percent=ram_percent,
            disk_percent=disk_percent
        )

        # Fetch updated server state
        updated_server = Server.get_by_id(server.id)
        health_status = updated_server.health_status if updated_server else 'Healthy'

        return True, {
            'metric_id': metric_id,
            'server_id': server.id,
            'server_name': server.server_name,
            'health_status': health_status,
            'alerts_triggered': len(alerts_triggered),
            'recorded_at': recorded_at
        }, 201

    @classmethod
    def record_heartbeat_only(cls, token):
        """
        Lightweight heartbeat ping without metrics payload.
        """
        if not token:
            return False, "Missing token", 401
        server = Server.get_by_token(token)
        if not server:
            return False, "Invalid token", 401

        Server.update_heartbeat(server.id, health_status='Healthy')
        return True, {
            'server_id': server.id,
            'server_name': server.server_name,
            'last_heartbeat': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }, 200
