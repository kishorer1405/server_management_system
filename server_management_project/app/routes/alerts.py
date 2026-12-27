from flask import Blueprint, render_template, request, redirect, url_for, flash, session, jsonify
from app.utils.decorators import login_required
from app.models.alert import Alert
from app.models.server import Server
from app.services.alert_service import AlertService

alerts_bp = Blueprint('alerts', __name__, url_prefix='/alerts')

@alerts_bp.route('')
@login_required
def index():
    status_filter = request.args.get('status', 'Active')
    severity_filter = request.args.get('severity', 'All')
    server_filter = request.args.get('server_id', 'All')

    alerts = Alert.get_all(
        status=status_filter,
        severity=severity_filter,
        server_id=server_filter if server_filter != 'All' else None,
        limit=100
    )
    counts = Alert.get_counts()
    servers = Server.get_all(include_inactive=False)

    return render_template(
        'alerts/list.html',
        alerts=alerts,
        counts=counts,
        servers=servers,
        selected_status=status_filter,
        selected_severity=severity_filter,
        selected_server=server_filter
    )

@alerts_bp.route('/<int:alert_id>/acknowledge', methods=['POST'])
@login_required
def acknowledge(alert_id):
    user_id = session.get('user_id')
    client_ip = request.remote_addr

    alert = AlertService.acknowledge_alert(alert_id, user_id=user_id, ip=client_ip)
    if alert:
        flash(f"Alert #{alert_id} ({alert.metric_type} on '{alert.server_name}') marked as Acknowledged.", "info")
    else:
        flash("Alert not found or already processed.", "warning")

    return redirect(request.referrer or url_for('alerts.index'))

@alerts_bp.route('/<int:alert_id>/resolve', methods=['POST'])
@login_required
def resolve(alert_id):
    user_id = session.get('user_id')
    client_ip = request.remote_addr

    alert = AlertService.resolve_alert(alert_id, user_id=user_id, ip=client_ip)
    if alert:
        flash(f"Alert #{alert_id} successfully marked as Resolved.", "success")
    else:
        flash("Alert not found.", "warning")

    return redirect(request.referrer or url_for('alerts.index'))

@alerts_bp.route('/<int:alert_id>')
@login_required
def detail(alert_id):
    alert = Alert.get_by_id(alert_id)
    if not alert:
        flash("Alert not found.", "danger")
        return redirect(url_for('alerts.index'))

    return jsonify({
        'id': alert.id,
        'server_name': alert.server_name,
        'ip_address': alert.ip_address,
        'metric_type': alert.metric_type,
        'current_value': alert.current_value,
        'threshold_value': alert.threshold_value,
        'severity': alert.severity,
        'status': alert.status,
        'description': alert.description,
        'created_at': str(alert.created_at),
        'resolved_at': str(alert.resolved_at) if alert.resolved_at else None
    })
