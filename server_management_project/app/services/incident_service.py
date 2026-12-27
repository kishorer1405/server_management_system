import logging
from datetime import datetime
from app.models.incident import Incident, IncidentNote
from app.models.user import User
from app.models.activity_log import ActivityLog

logger = logging.getLogger(__name__)

class IncidentService:
    CATEGORY_MAP = {
        'CPU': 'Processor / Compute',
        'RAM': 'Memory Infrastructure',
        'DISK': 'Storage / File System',
        'AVAILABILITY': 'Server Availability'
    }

    @classmethod
    def convert_alert_to_incident(cls, alert, server):
        """
        Automatically converts a Critical alert into an ITSM incident.
        Implements strict deduplication so only one open incident exists per condition.
        """
        if not alert or alert.severity != 'Critical':
            return None

        # Category
        category = cls.CATEGORY_MAP.get(alert.metric_type, 'Infrastructure Incident')

        # 1. Deduplication Check by Alert ID
        existing = Incident.get_active_for_alert(alert.id)
        if existing:
            logger.info(f"Open incident {existing.incident_number} already exists for alert #{alert.id}. Skipping duplicate creation.")
            return existing

        # 2. Deduplication Check by Server and Category
        existing_on_server = Incident.get_active_for_server_and_category(server.id, category)
        if existing_on_server:
            logger.info(f"Open incident {existing_on_server.incident_number} already active on server '{server.server_name}' for {category}. Skipping duplicate creation.")
            return existing_on_server

        # Short description
        if alert.metric_type == 'AVAILABILITY':
            short_desc = f"[CRITICAL] Server '{server.server_name}' is Offline / Heartbeat Lost"
        else:
            reading_str = f"{alert.current_value:.1f}%" if alert.current_value is not None else "Critical"
            short_desc = f"[CRITICAL] {alert.metric_type} utilization reached {reading_str} on {server.server_name}"

        # Detailed description
        details = (
            f"Automated incident generated from Critical Alert #{alert.id}.\n\n"
            f"Affected Server: {server.server_name} ({server.ip_address})\n"
            f"Environment    : {server.environment}\n"
            f"Operating Sys  : {server.os}\n"
            f"Metric Type    : {alert.metric_type}\n"
            f"Observed Value : {alert.current_value if alert.current_value is not None else 'N/A'}%\n"
            f"Threshold Limit: {alert.threshold_value if alert.threshold_value is not None else 'N/A'}%\n"
            f"Alert Summary  : {alert.description}\n"
            f"Triggered At   : {alert.created_at}\n"
        )

        priority = 'Critical'

        # Create Incident
        incident = Incident.create(
            server_id=server.id,
            alert_id=alert.id,
            category=category,
            short_description=short_desc,
            detailed_description=details,
            priority=priority,
            assigned_to=None  # Unassigned by default, awaits technician pickup or admin assignment
        )

        # Add initial system work note (user_id = 1 for admin/system)
        IncidentNote.create(
            incident_id=incident.id,
            user_id=1,
            note=f"Automated System: Incident created from Critical Alert #{alert.id} ({alert.metric_type}). Ticket status: New.",
            note_type='Work Note'
        )

        ActivityLog.log(
            user_id=1,
            action='INCIDENT_CREATED',
            details=f"Incident {incident.incident_number} created automatically for server '{server.server_name}' [{alert.metric_type}].",
            ip_address='127.0.0.1'
        )

        logger.info(f"Automatically created incident {incident.incident_number} for server '{server.server_name}' ({alert.metric_type}).")
        return incident

    @classmethod
    def assign_incident(cls, incident_id, technician_id, assigned_by_user_id=None, ip=None):
        incident = Incident.get_by_id(incident_id)
        if not incident:
            return None, "Incident not found."

        technician = User.get_by_id(technician_id)
        if not technician:
            return None, "Technician not found."

        updated = Incident.assign(incident_id, technician_id)

        # Add timeline note
        actor_name = "Administrator"
        if assigned_by_user_id:
            actor = User.get_by_id(assigned_by_user_id)
            if actor:
                actor_name = actor.full_name

        note_text = f"Incident assigned to {technician.full_name} (@{technician.username}) by {actor_name}."
        IncidentNote.create(incident_id, assigned_by_user_id or 1, note_text, 'Status Change')

        ActivityLog.log(
            user_id=assigned_by_user_id,
            action='INCIDENT_ASSIGNED',
            details=f"Incident {incident.incident_number} assigned to {technician.full_name}.",
            ip_address=ip
        )
        return updated, None

    @classmethod
    def update_status(cls, incident_id, new_status, user_id, ip=None):
        valid_statuses = ['New', 'Assigned', 'In Progress', 'On Hold', 'Resolved', 'Closed']
        if new_status not in valid_statuses:
            return None, f"Invalid status '{new_status}'."

        incident = Incident.get_by_id(incident_id)
        if not incident:
            return None, "Incident not found."

        old_status = incident.status
        updated = Incident.update_status(incident_id, new_status)

        note_text = f"Status transitioned from '{old_status}' to '{new_status}'."
        IncidentNote.create(incident_id, user_id, note_text, 'Status Change')

        ActivityLog.log(
            user_id=user_id,
            action='INCIDENT_STATUS_CHANGED',
            details=f"Incident {incident.incident_number} status changed to '{new_status}'.",
            ip_address=ip
        )
        return updated, None

    @classmethod
    def add_work_note(cls, incident_id, note_text, user_id, ip=None):
        if not note_text or not note_text.strip():
            return None, "Note text cannot be empty."

        incident = Incident.get_by_id(incident_id)
        if not incident:
            return None, "Incident not found."

        note_id = IncidentNote.create(incident_id, user_id, note_text.strip(), 'Work Note')

        ActivityLog.log(
            user_id=user_id,
            action='INCIDENT_NOTE_ADDED',
            details=f"Work note added to incident {incident.incident_number}.",
            ip_address=ip
        )
        return note_id, None

    @classmethod
    def resolve_incident(cls, incident_id, resolution_notes, user_id, ip=None):
        if not resolution_notes or not resolution_notes.strip():
            return None, "Resolution notes are required to resolve an incident."

        incident = Incident.get_by_id(incident_id)
        if not incident:
            return None, "Incident not found."

        updated = Incident.resolve(incident_id, resolution_notes.strip())

        # Add resolution note
        note_text = f"Incident marked Resolved.\nResolution Details: {resolution_notes.strip()}"
        IncidentNote.create(incident_id, user_id, note_text, 'Resolution')

        ActivityLog.log(
            user_id=user_id,
            action='INCIDENT_RESOLVED',
            details=f"Incident {incident.incident_number} resolved.",
            ip_address=ip
        )
        return updated, None
