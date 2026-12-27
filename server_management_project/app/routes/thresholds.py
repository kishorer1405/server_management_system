from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from app.utils.decorators import login_required, admin_required
from app.models.threshold import Threshold
from app.models.server import Server
from app.services.threshold_service import ThresholdService

thresholds_bp = Blueprint('thresholds', __name__, url_prefix='/thresholds')

@thresholds_bp.route('')
@login_required
def index():
    global_thresholds = Threshold.get_global_thresholds()
    server_overrides = Threshold.get_all_server_overrides()
    servers = Server.get_all(include_inactive=False)

    return render_template(
        'thresholds/index.html',
        global_thresholds=global_thresholds,
        server_overrides=server_overrides,
        servers=servers
    )

@thresholds_bp.route('/global', methods=['POST'])
@admin_required
def update_global():
    cpu_warn = request.form.get('cpu_warning')
    cpu_crit = request.form.get('cpu_critical')
    ram_warn = request.form.get('ram_warning')
    ram_crit = request.form.get('ram_critical')
    disk_warn = request.form.get('disk_warning')
    disk_crit = request.form.get('disk_critical')

    user_id = session.get('user_id')
    client_ip = request.remote_addr

    success, err = ThresholdService.update_global_thresholds(
        cpu_warn, cpu_crit, ram_warn, ram_crit, disk_warn, disk_crit,
        user_id=user_id, ip=client_ip
    )

    if not success:
        flash(err, 'danger')
    else:
        flash('Global monitoring thresholds successfully updated. Future metrics will be evaluated against these new limits.', 'success')

    return redirect(url_for('thresholds.index'))

@thresholds_bp.route('/server', methods=['POST'])
@admin_required
def set_server_override():
    server_id = request.form.get('server_id')
    metric_type = request.form.get('metric_type')
    warning_val = request.form.get('warning_val')
    critical_val = request.form.get('critical_val')

    user_id = session.get('user_id')
    client_ip = request.remote_addr

    success, err = ThresholdService.set_server_threshold(
        server_id=server_id,
        metric_type=metric_type,
        warning_val=warning_val,
        critical_val=critical_val,
        user_id=user_id,
        ip=client_ip
    )

    if not success:
        flash(err, 'danger')
    else:
        flash(f'Custom {metric_type} threshold override saved for server.', 'success')

    return redirect(url_for('thresholds.index'))

@thresholds_bp.route('/server/<int:server_id>/<metric_type>/delete', methods=['POST'])
@admin_required
def delete_server_override(server_id, metric_type):
    user_id = session.get('user_id')
    client_ip = request.remote_addr

    ThresholdService.remove_server_threshold(server_id, metric_type, user_id=user_id, ip=client_ip)
    flash(f'Custom {metric_type} threshold override removed. Reverted to global default.', 'info')
    return redirect(url_for('thresholds.index'))
