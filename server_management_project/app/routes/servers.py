from flask import Blueprint, render_template, request, redirect, url_for, flash, session, abort
from app.utils.decorators import login_required, admin_required
from app.models.server import Server
from app.models.metric import ServerMetric
from app.services.server_service import ServerService
from database.connection import execute_query

servers_bp = Blueprint('servers', __name__, url_prefix='/servers')

@servers_bp.route('')
@login_required
def index():
    env_filter = request.args.get('environment')
    search_query = request.args.get('q')

    # Fetch servers with last metric stats
    query = """
        SELECT s.*, u.full_name AS creator_name,
               (SELECT cpu_percent FROM server_metrics sm WHERE sm.server_id = s.id ORDER BY recorded_at DESC, id DESC LIMIT 1) AS last_cpu,
               (SELECT ram_percent FROM server_metrics sm WHERE sm.server_id = s.id ORDER BY recorded_at DESC, id DESC LIMIT 1) AS last_ram,
               (SELECT disk_percent FROM server_metrics sm WHERE sm.server_id = s.id ORDER BY recorded_at DESC, id DESC LIMIT 1) AS last_disk,
               (SELECT uptime_seconds FROM server_metrics sm WHERE sm.server_id = s.id ORDER BY recorded_at DESC, id DESC LIMIT 1) AS last_uptime
        FROM servers s
        LEFT JOIN users u ON s.created_by = u.id
        WHERE 1=1
    """
    params = []
    if env_filter and env_filter != 'All':
        query += " AND s.environment = %s"
        params.append(env_filter)
    if search_query:
        query += " AND (s.server_name LIKE %s OR s.ip_address LIKE %s OR s.description LIKE %s)"
        wildcard = f"%{search_query.strip()}%"
        params.extend([wildcard, wildcard, wildcard])
    query += " ORDER BY s.created_at DESC"

    servers = execute_query(query, tuple(params), fetchall=True) or []

    return render_template(
        'servers/list.html',
        servers=servers,
        selected_env=env_filter or 'All',
        search_query=search_query or ''
    )

@servers_bp.route('/create', methods=['GET', 'POST'])
@admin_required
def create():
    if request.method == 'POST':
        server_name = request.form.get('server_name', '').strip()
        ip_address = request.form.get('ip_address', '').strip()
        os_name = request.form.get('os', 'Linux Ubuntu').strip()
        environment = request.form.get('environment', 'Production')
        description = request.form.get('description', '').strip()
        user_id = session.get('user_id')
        client_ip = request.remote_addr

        server, errors = ServerService.register_server(
            server_name=server_name,
            ip_address=ip_address,
            os_name=os_name,
            environment=environment,
            description=description,
            user_id=user_id,
            ip=client_ip
        )

        if errors:
            for err in errors:
                flash(err, 'danger')
            return render_template('servers/create.html', form=request.form)

        flash(f"Server '{server.server_name}' successfully registered! Secure agent token generated.", 'success')
        return redirect(url_for('servers.detail', server_id=server.id))

    return render_template('servers/create.html')

@servers_bp.route('/<int:server_id>')
@login_required
def detail(server_id):
    server = Server.get_by_id(server_id)
    if not server:
        flash("Server not found.", "danger")
        return redirect(url_for('servers.index'))

    latest_metric = ServerMetric.get_latest_for_server(server_id)
    history_metrics = ServerMetric.get_history_for_server(server_id, limit=15)

    # Server creator info
    creator_name = "System"
    if server.created_by:
        creator_row = execute_query("SELECT full_name FROM users WHERE id = %s", (server.created_by,), fetchone=True)
        if creator_row:
            creator_name = creator_row['full_name']

    # Generate sample installation command and config snippet
    host_url = request.host_url.rstrip('/')
    agent_config_snippet = f'''{{
  "server_url": "{host_url}/api/v1/metrics",
  "token": "{server.agent_token}",
  "interval_seconds": 30
}}'''

    return render_template(
        'servers/detail.html',
        server=server,
        latest_metric=latest_metric,
        history_metrics=history_metrics,
        creator_name=creator_name,
        host_url=host_url,
        agent_config_snippet=agent_config_snippet
    )

@servers_bp.route('/<int:server_id>/edit', methods=['GET', 'POST'])
@admin_required
def edit(server_id):
    server = Server.get_by_id(server_id)
    if not server:
        flash("Server not found.", "danger")
        return redirect(url_for('servers.index'))

    if request.method == 'POST':
        server_name = request.form.get('server_name', '').strip()
        ip_address = request.form.get('ip_address', '').strip()
        os_name = request.form.get('os', 'Linux Ubuntu').strip()
        environment = request.form.get('environment', 'Production')
        description = request.form.get('description', '').strip()
        monitoring_status = request.form.get('monitoring_status', 'Active')
        user_id = session.get('user_id')
        client_ip = request.remote_addr

        updated_server, errors = ServerService.update_server(
            server_id=server_id,
            server_name=server_name,
            ip_address=ip_address,
            os_name=os_name,
            environment=environment,
            description=description,
            monitoring_status=monitoring_status,
            user_id=user_id,
            ip=client_ip
        )

        if errors:
            for err in errors:
                flash(err, 'danger')
            return render_template('servers/edit.html', server=server)

        flash(f"Server '{updated_server.server_name}' updated successfully.", 'success')
        return redirect(url_for('servers.detail', server_id=server_id))

    return render_template('servers/edit.html', server=server)

@servers_bp.route('/<int:server_id>/toggle-active', methods=['POST'])
@admin_required
def toggle_active(server_id):
    server = Server.get_by_id(server_id)
    if not server:
        flash("Server not found.", "danger")
        return redirect(url_for('servers.index'))

    new_state = not server.is_active
    user_id = session.get('user_id')
    client_ip = request.remote_addr

    ServerService.toggle_active(server_id, new_state, user_id=user_id, ip=client_ip)
    state_str = "activated" if new_state else "deactivated"
    flash(f"Server '{server.server_name}' has been {state_str}.", 'info')
    return redirect(url_for('servers.detail', server_id=server_id))

@servers_bp.route('/<int:server_id>/regenerate-token', methods=['POST'])
@admin_required
def regenerate_token(server_id):
    server = Server.get_by_id(server_id)
    if not server:
        flash("Server not found.", "danger")
        return redirect(url_for('servers.index'))

    user_id = session.get('user_id')
    client_ip = request.remote_addr

    new_token, err = ServerService.regenerate_token(server_id, user_id=user_id, ip=client_ip)
    if err:
        flash(err, 'danger')
    else:
        flash("Agent token successfully regenerated. Please update the agent's config.json on the server.", 'success')
    return redirect(url_for('servers.detail', server_id=server_id))

@servers_bp.route('/<int:server_id>/delete', methods=['POST'])
@admin_required
def delete(server_id):
    server = Server.get_by_id(server_id)
    if not server:
        flash("Server not found.", "danger")
        return redirect(url_for('servers.index'))

    sname = server.server_name
    user_id = session.get('user_id')
    client_ip = request.remote_addr

    success, err = ServerService.delete_server(server_id, user_id=user_id, ip=client_ip)
    if success:
        flash(f"Server '{sname}' and all associated metrics have been deleted.", 'success')
    else:
        flash(f"Error deleting server: {err}", 'danger')
    return redirect(url_for('servers.index'))
