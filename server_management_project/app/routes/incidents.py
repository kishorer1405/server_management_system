from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from app.utils.decorators import login_required, admin_required
from app.models.incident import Incident, IncidentNote
from app.models.server import Server
from app.models.user import User
from app.models.metric import ServerMetric
from app.models.alert import Alert
from app.services.incident_service import IncidentService

incidents_bp = Blueprint('incidents', __name__, url_prefix='/incidents')

@incidents_bp.route('')
@login_required
def index():
    status_filter = request.args.get('status', 'Open')
    priority_filter = request.args.get('priority', 'All')
    assigned_filter = request.args.get('assigned_to', 'All')
    server_filter = request.args.get('server_id', 'All')

    incidents = Incident.get_all(
        status=status_filter,
        priority=priority_filter,
        assigned_to=assigned_filter,
        server_id=server_filter,
        limit=100
    )

    counts = Incident.get_counts()
    technicians = User.get_all_technicians()
    servers = Server.get_all(include_inactive=False)

    return render_template(
        'incidents/list.html',
        incidents=incidents,
        counts=counts,
        technicians=technicians,
        servers=servers,
        selected_status=status_filter,
        selected_priority=priority_filter,
        selected_assigned=assigned_filter,
        selected_server=server_filter
    )

@incidents_bp.route('/<int:incident_id>')
@login_required
def detail(incident_id):
    incident = Incident.get_by_id(incident_id)
    if not incident:
        flash("Incident not found.", "danger")
        return redirect(url_for('incidents.index'))

    server = Server.get_by_id(incident.server_id)
    latest_metric = ServerMetric.get_latest_for_server(incident.server_id) if server else None
    alert = Alert.get_by_id(incident.alert_id) if incident.alert_id else None
    notes = IncidentNote.get_for_incident(incident_id)
    technicians = User.get_all_technicians()

    return render_template(
        'incidents/detail.html',
        incident=incident,
        server=server,
        latest_metric=latest_metric,
        alert=alert,
        notes=notes,
        technicians=technicians
    )

@incidents_bp.route('/<int:incident_id>/assign', methods=['POST'])
@login_required
def assign(incident_id):
    technician_id = request.form.get('technician_id')
    user_id = session.get('user_id')
    user_role = session.get('role')
    client_ip = request.remote_addr

    # Technicians can self-assign; Admins can assign to any technician
    if user_role == 'TECHNICIAN':
        technician_id = user_id

    if not technician_id:
        flash("Please select a technician.", "warning")
        return redirect(url_for('incidents.detail', incident_id=incident_id))

    updated, err = IncidentService.assign_incident(
        incident_id=incident_id,
        technician_id=int(technician_id),
        assigned_by_user_id=user_id,
        ip=client_ip
    )

    if err:
        flash(err, "danger")
    else:
        flash(f"Incident {updated.incident_number} successfully assigned to {updated.technician_name}.", "success")

    return redirect(url_for('incidents.detail', incident_id=incident_id))

@incidents_bp.route('/<int:incident_id>/status', methods=['POST'])
@login_required
def update_status(incident_id):
    new_status = request.form.get('status')
    user_id = session.get('user_id')
    client_ip = request.remote_addr

    updated, err = IncidentService.update_status(
        incident_id=incident_id,
        new_status=new_status,
        user_id=user_id,
        ip=client_ip
    )

    if err:
        flash(err, "danger")
    else:
        flash(f"Incident status updated to '{new_status}'.", "info")

    return redirect(url_for('incidents.detail', incident_id=incident_id))

@incidents_bp.route('/<int:incident_id>/notes', methods=['POST'])
@login_required
def add_note(incident_id):
    note_text = request.form.get('note_text', '').strip()
    user_id = session.get('user_id')
    client_ip = request.remote_addr

    if not note_text:
        flash("Work note cannot be blank.", "warning")
        return redirect(url_for('incidents.detail', incident_id=incident_id))

    note_id, err = IncidentService.add_work_note(
        incident_id=incident_id,
        note_text=note_text,
        user_id=user_id,
        ip=client_ip
    )

    if err:
        flash(err, "danger")
    else:
        flash("Investigation work note added to incident activity log.", "success")

    return redirect(url_for('incidents.detail', incident_id=incident_id))

@incidents_bp.route('/<int:incident_id>/resolve', methods=['POST'])
@login_required
def resolve(incident_id):
    resolution_notes = request.form.get('resolution_notes', '').strip()
    user_id = session.get('user_id')
    client_ip = request.remote_addr

    if not resolution_notes:
        flash("Resolution details are required to resolve an incident.", "warning")
        return redirect(url_for('incidents.detail', incident_id=incident_id))

    updated, err = IncidentService.resolve_incident(
        incident_id=incident_id,
        resolution_notes=resolution_notes,
        user_id=user_id,
        ip=client_ip
    )

    if err:
        flash(err, "danger")
    else:
        flash(f"Incident {updated.incident_number} has been resolved and closed successfully.", "success")

    return redirect(url_for('incidents.detail', incident_id=incident_id))

@incidents_bp.route('/<int:incident_id>/servicenow-sync', methods=['POST'])
@login_required
def sync_servicenow(incident_id):
    incident = Incident.get_by_id(incident_id)
    if not incident:
        flash("Incident not found.", "danger")
        return redirect(url_for('incidents.index'))

    server = Server.get_by_id(incident.server_id)
    from app.integrations.servicenow import ServiceNowIntegration
    snow = ServiceNowIntegration()
    success, msg, ext_id = snow.sync_incident(incident, server)

    if success:
        flash(f"Incident synchronized with ServiceNow! External Ticket ID: {ext_id}", "success")
    else:
        flash(f"ServiceNow synchronization alert: {msg}", "warning")

    return redirect(url_for('incidents.detail', incident_id=incident_id))
