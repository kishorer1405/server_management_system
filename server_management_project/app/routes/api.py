from datetime import datetime
from flask import Blueprint, request, jsonify
from app.services.metric_service import MetricService
from app.models.server import Server
from app.models.metric import ServerMetric

api_bp = Blueprint('api', __name__, url_prefix='/api/v1')

def extract_token():
    # 1. Custom HTTP Header
    token = request.headers.get('X-Server-Token')
    if token:
        return token.strip()
    
    # 2. Authorization Bearer
    auth_header = request.headers.get('Authorization')
    if auth_header and auth_header.startswith('Bearer '):
        return auth_header.split(' ', 1)[1].strip()

    # 3. Payload fallback
    if request.is_json and request.json:
        return request.json.get('token')
    return None

@api_bp.route('/health', methods=['GET'])
def health():
    return jsonify({
        'status': 'UP',
        'service': 'PulseGuard ITSM Server Monitoring API',
        'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    }), 200

@api_bp.route('/metrics', methods=['POST'])
def receive_metrics():
    """
    Primary ingestion endpoint for monitored Linux servers.
    Requires token authentication via X-Server-Token header.
    """
    token = extract_token()
    if not token:
        return jsonify({
            'status': 'error',
            'message': 'Missing authentication token. Provide X-Server-Token header.'
        }), 401

    if not request.is_json:
        return jsonify({
            'status': 'error',
            'message': 'Content-Type must be application/json'
        }), 400

    payload = request.get_json()
    success, result, status_code = MetricService.ingest_agent_metrics(token, payload)

    if not success:
        return jsonify({
            'status': 'error',
            'message': result
        }), status_code

    return jsonify({
        'status': 'success',
        'message': 'Server metrics recorded successfully.',
        'data': result
    }), status_code

@api_bp.route('/heartbeat', methods=['POST'])
def heartbeat():
    """
    Lightweight heartbeat endpoint for ping checks.
    """
    token = extract_token()
    if not token:
        return jsonify({'status': 'error', 'message': 'Missing token'}), 401

    success, result, status_code = MetricService.record_heartbeat_only(token)
    if not success:
        return jsonify({'status': 'error', 'message': result}), status_code

    return jsonify({
        'status': 'success',
        'message': 'Heartbeat acknowledged',
        'data': result
    }), status_code

@api_bp.route('/servers/<int:server_id>/metrics/latest', methods=['GET'])
def get_latest_metrics(server_id):
    """
    Retrieve latest metric reading for a server (used by live polling).
    """
    server = Server.get_by_id(server_id)
    if not server:
        return jsonify({'status': 'error', 'message': 'Server not found'}), 404

    latest = ServerMetric.get_latest_for_server(server_id)
    return jsonify({
        'status': 'success',
        'server': {
            'id': server.id,
            'name': server.server_name,
            'health_status': server.health_status,
            'last_heartbeat': str(server.last_heartbeat)
        },
        'metrics': latest.to_dict() if latest else None
    }), 200

@api_bp.route('/servers/<int:server_id>/metrics/history', methods=['GET'])
def get_metrics_history(server_id):
    """
    Retrieve recent historical metrics for charting.
    """
    server = Server.get_by_id(server_id)
    if not server:
        return jsonify({'status': 'error', 'message': 'Server not found'}), 404

    limit = min(int(request.args.get('limit', 20)), 100)
    history = ServerMetric.get_history_for_server(server_id, limit=limit)

    return jsonify({
        'status': 'success',
        'server_id': server_id,
        'count': len(history),
        'metrics': [m.to_dict() for m in reversed(history)]  # Chronological order
    }), 200

@api_bp.route('/dashboard/stats', methods=['GET'])
def get_dashboard_stats():
    """
    Returns real-time summary statistics for live frontend polling without page reload.
    """
    from database.connection import execute_query

    server_stats = execute_query("""
        SELECT 
            COUNT(*) AS total_servers,
            SUM(CASE WHEN health_status = 'Healthy' AND monitoring_status = 'Active' THEN 1 ELSE 0 END) AS online_servers,
            SUM(CASE WHEN health_status = 'Offline' OR monitoring_status = 'Inactive' THEN 1 ELSE 0 END) AS offline_servers,
            SUM(CASE WHEN health_status = 'Warning' THEN 1 ELSE 0 END) AS warning_servers,
            SUM(CASE WHEN health_status = 'Critical' THEN 1 ELSE 0 END) AS critical_servers
        FROM servers
        WHERE is_active = 1
    """, fetchone=True) or {}

    alert_stats = execute_query("""
        SELECT 
            SUM(CASE WHEN severity = 'Warning' AND status = 'Active' THEN 1 ELSE 0 END) AS warning_alerts,
            SUM(CASE WHEN severity = 'Critical' AND status = 'Active' THEN 1 ELSE 0 END) AS critical_alerts
        FROM alerts
    """, fetchone=True) or {}

    incident_stats = execute_query("""
        SELECT 
            SUM(CASE WHEN status IN ('New', 'Assigned', 'In Progress', 'On Hold') THEN 1 ELSE 0 END) AS open_incidents,
            SUM(CASE WHEN status = 'Resolved' THEN 1 ELSE 0 END) AS resolved_incidents
        FROM incidents
    """, fetchone=True) or {}

    return jsonify({
        'status': 'success',
        'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'data': {
            'total_servers': int(server_stats.get('total_servers') or 0),
            'online_servers': int(server_stats.get('online_servers') or 0),
            'offline_servers': int(server_stats.get('offline_servers') or 0),
            'warning_alerts': int(alert_stats.get('warning_alerts') or 0),
            'critical_alerts': int(alert_stats.get('critical_alerts') or 0),
            'open_incidents': int(incident_stats.get('open_incidents') or 0),
            'resolved_incidents': int(incident_stats.get('resolved_incidents') or 0)
        }
    }), 200

@api_bp.route('/dashboard/charts', methods=['GET'])
def get_dashboard_charts():
    """
    Returns structured datasets for Chart.js interactive charts.
    """
    from database.connection import execute_query

    # 1. Health Distribution
    health_row = execute_query("""
        SELECT 
            SUM(CASE WHEN health_status = 'Healthy' AND monitoring_status = 'Active' THEN 1 ELSE 0 END) AS healthy,
            SUM(CASE WHEN health_status = 'Warning' THEN 1 ELSE 0 END) AS warning,
            SUM(CASE WHEN health_status = 'Critical' THEN 1 ELSE 0 END) AS critical,
            SUM(CASE WHEN health_status = 'Offline' OR monitoring_status = 'Inactive' THEN 1 ELSE 0 END) AS offline
        FROM servers
        WHERE is_active = 1
    """, fetchone=True) or {}

    # 2. Alert Severity
    alert_row = execute_query("""
        SELECT 
            SUM(CASE WHEN severity = 'Critical' AND status = 'Active' THEN 1 ELSE 0 END) AS critical,
            SUM(CASE WHEN severity = 'Warning' AND status = 'Active' THEN 1 ELSE 0 END) AS warning
        FROM alerts
    """, fetchone=True) or {}

    # 3. Incident Status
    inc_row = execute_query("""
        SELECT 
            SUM(CASE WHEN status = 'New' THEN 1 ELSE 0 END) AS new_inc,
            SUM(CASE WHEN status = 'Assigned' THEN 1 ELSE 0 END) AS assigned,
            SUM(CASE WHEN status = 'In Progress' THEN 1 ELSE 0 END) AS in_progress,
            SUM(CASE WHEN status = 'On Hold' THEN 1 ELSE 0 END) AS on_hold,
            SUM(CASE WHEN status = 'Resolved' THEN 1 ELSE 0 END) AS resolved
        FROM incidents
    """, fetchone=True) or {}

    # 4. Timeseries metrics trend (average CPU, RAM, Disk over last 12 readings)
    trend_rows = execute_query("""
        SELECT 
            DATE_FORMAT(recorded_at, '%%H:%%i') AS time_label,
            ROUND(AVG(cpu_percent), 1) AS avg_cpu,
            ROUND(AVG(ram_percent), 1) AS avg_ram,
            ROUND(AVG(disk_percent), 1) AS avg_disk
        FROM server_metrics
        GROUP BY DATE_FORMAT(recorded_at, '%%Y-%%m-%%d %%H:%%i')
        ORDER BY MIN(recorded_at) DESC
        LIMIT 12
    """, fetchall=True) or []

    # Reverse to chronological order
    trend_rows.reverse()

    return jsonify({
        'status': 'success',
        'charts': {
            'health_distribution': {
                'labels': ['Healthy', 'Warning', 'Critical', 'Offline'],
                'data': [
                    int(health_row.get('healthy') or 0),
                    int(health_row.get('warning') or 0),
                    int(health_row.get('critical') or 0),
                    int(health_row.get('offline') or 0)
                ],
                'colors': ['#10b981', '#f59e0b', '#ef4444', '#94a3b8']
            },
            'alert_severity': {
                'labels': ['Critical', 'Warning'],
                'data': [
                    int(alert_row.get('critical') or 0),
                    int(alert_row.get('warning') or 0)
                ],
                'colors': ['#ef4444', '#f59e0b']
            },
            'incident_status': {
                'labels': ['New', 'Assigned', 'In Progress', 'On Hold', 'Resolved'],
                'data': [
                    int(inc_row.get('new_inc') or 0),
                    int(inc_row.get('assigned') or 0),
                    int(inc_row.get('in_progress') or 0),
                    int(inc_row.get('on_hold') or 0),
                    int(inc_row.get('resolved') or 0)
                ],
                'colors': ['#3b82f6', '#06b6d4', '#f59e0b', '#8b5cf6', '#10b981']
            },
            'metrics_trend': {
                'labels': [r['time_label'] for r in trend_rows] or ['12:00', '12:05', '12:10'],
                'cpu': [float(r['avg_cpu']) for r in trend_rows] or [0],
                'ram': [float(r['avg_ram']) for r in trend_rows] or [0],
                'disk': [float(r['avg_disk']) for r in trend_rows] or [0]
            }
        }
    }), 200
