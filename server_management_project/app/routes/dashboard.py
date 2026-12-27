from flask import Blueprint, render_template, redirect, url_for, session, jsonify
from app.utils.decorators import login_required, admin_required, technician_required
from database.connection import execute_query
from app.services.auth_service import AuthService

dashboard_bp = Blueprint('dashboard', __name__, url_prefix='')

@dashboard_bp.route('/')
def index():
    if 'user_id' not in session:
        return redirect(url_for('auth.login'))
    if session.get('role') == 'ADMIN':
        return redirect(url_for('dashboard.admin_dashboard'))
    return redirect(url_for('dashboard.technician_dashboard'))

@dashboard_bp.route('/admin/dashboard')
@admin_required
def admin_dashboard():
    # Server statistics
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

    # Alert statistics
    alert_stats = execute_query("""
        SELECT 
            SUM(CASE WHEN severity = 'Warning' AND status = 'Active' THEN 1 ELSE 0 END) AS warning_alerts,
            SUM(CASE WHEN severity = 'Critical' AND status = 'Active' THEN 1 ELSE 0 END) AS critical_alerts,
            COUNT(*) AS total_alerts
        FROM alerts
    """, fetchone=True) or {}

    # Incident statistics
    incident_stats = execute_query("""
        SELECT 
            SUM(CASE WHEN status IN ('New', 'Assigned', 'In Progress', 'On Hold') THEN 1 ELSE 0 END) AS open_incidents,
            SUM(CASE WHEN status IN ('Resolved', 'Closed') THEN 1 ELSE 0 END) AS resolved_incidents,
            COUNT(*) AS total_incidents
        FROM incidents
    """, fetchone=True) or {}

    # Registered servers list
    servers = execute_query("""
        SELECT s.*, 
               (SELECT cpu_percent FROM server_metrics sm WHERE sm.server_id = s.id ORDER BY recorded_at DESC LIMIT 1) AS last_cpu,
               (SELECT ram_percent FROM server_metrics sm WHERE sm.server_id = s.id ORDER BY recorded_at DESC LIMIT 1) AS last_ram,
               (SELECT disk_percent FROM server_metrics sm WHERE sm.server_id = s.id ORDER BY recorded_at DESC LIMIT 1) AS last_disk
        FROM servers s
        WHERE s.is_active = 1
        ORDER BY s.created_at DESC
    """, fetchall=True) or []

    # Recent alerts
    recent_alerts = execute_query("""
        SELECT a.*, s.server_name, s.ip_address
        FROM alerts a
        JOIN servers s ON a.server_id = s.id
        ORDER BY a.created_at DESC
        LIMIT 6
    """, fetchall=True) or []

    # Recent incidents
    recent_incidents = execute_query("""
        SELECT i.*, s.server_name, u.full_name AS technician_name
        FROM incidents i
        JOIN servers s ON i.server_id = s.id
        LEFT JOIN users u ON i.assigned_to = u.id
        ORDER BY i.created_at DESC
        LIMIT 6
    """, fetchall=True) or []

    stats = {
        'total_servers': server_stats.get('total_servers') or 0,
        'online_servers': server_stats.get('online_servers') or 0,
        'offline_servers': server_stats.get('offline_servers') or 0,
        'warning_alerts': alert_stats.get('warning_alerts') or 0,
        'critical_alerts': alert_stats.get('critical_alerts') or 0,
        'open_incidents': incident_stats.get('open_incidents') or 0,
        'resolved_incidents': incident_stats.get('resolved_incidents') or 0,
    }

    return render_template(
        'dashboard/admin_dashboard.html',
        stats=stats,
        servers=servers,
        recent_alerts=recent_alerts,
        recent_incidents=recent_incidents
    )

@dashboard_bp.route('/technician/dashboard')
@technician_required
def technician_dashboard():
    user_id = session.get('user_id')
    
    # Technician incident stats
    tech_stats = execute_query("""
        SELECT 
            COUNT(*) AS total_assigned,
            SUM(CASE WHEN status IN ('Assigned', 'In Progress') THEN 1 ELSE 0 END) AS active_incidents,
            SUM(CASE WHEN status = 'Resolved' THEN 1 ELSE 0 END) AS resolved_incidents,
            SUM(CASE WHEN priority = 'Critical' AND status NOT IN ('Resolved', 'Closed') THEN 1 ELSE 0 END) AS critical_assigned
        FROM incidents
        WHERE assigned_to = %s
    """, (user_id,), fetchone=True) or {}

    # Assigned incidents list
    assigned_incidents = execute_query("""
        SELECT i.*, s.server_name, s.ip_address, s.environment, s.health_status
        FROM incidents i
        JOIN servers s ON i.server_id = s.id
        WHERE i.assigned_to = %s
        ORDER BY 
            CASE i.priority 
                WHEN 'Critical' THEN 1 
                WHEN 'High' THEN 2 
                WHEN 'Medium' THEN 3 
                ELSE 4 
            END,
            i.created_at DESC
    """, (user_id,), fetchall=True) or []

    # Unassigned open incidents pool
    unassigned_incidents = execute_query("""
        SELECT i.*, s.server_name, s.ip_address, s.environment
        FROM incidents i
        JOIN servers s ON i.server_id = s.id
        WHERE i.assigned_to IS NULL AND i.status = 'New'
        ORDER BY i.created_at DESC
        LIMIT 5
    """, fetchall=True) or []

    # Monitored servers quick watch
    servers = execute_query("""
        SELECT s.*, 
               (SELECT cpu_percent FROM server_metrics sm WHERE sm.server_id = s.id ORDER BY recorded_at DESC LIMIT 1) AS last_cpu,
               (SELECT ram_percent FROM server_metrics sm WHERE sm.server_id = s.id ORDER BY recorded_at DESC LIMIT 1) AS last_ram,
               (SELECT disk_percent FROM server_metrics sm WHERE sm.server_id = s.id ORDER BY recorded_at DESC LIMIT 1) AS last_disk
        FROM servers s
        WHERE s.is_active = 1
        ORDER BY s.health_status DESC, s.server_name ASC
    """, fetchall=True) or []

    stats = {
        'total_assigned': tech_stats.get('total_assigned') or 0,
        'active_incidents': tech_stats.get('active_incidents') or 0,
        'resolved_incidents': tech_stats.get('resolved_incidents') or 0,
        'critical_assigned': tech_stats.get('critical_assigned') or 0
    }

    return render_template(
        'dashboard/technician_dashboard.html',
        stats=stats,
        assigned_incidents=assigned_incidents,
        unassigned_incidents=unassigned_incidents,
        servers=servers
    )
