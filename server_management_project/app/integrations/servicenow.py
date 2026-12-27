import os
import logging
import requests
from database.connection import execute_query

logger = logging.getLogger(__name__)

class ServiceNowIntegration:
    """
    ServiceNow Incident Management REST API Adapter.
    Synchronizes critical local incidents with an external ServiceNow instance.
    Includes mock simulation fallback and resilient error handling so local operations never break.
    """
    def __init__(self):
        self.enabled = os.getenv('SERVICENOW_ENABLED', '0') == '1'
        self.instance = os.getenv('SERVICENOW_INSTANCE', 'dev-itsm')
        self.username = os.getenv('SERVICENOW_USER', 'admin')
        self.password = os.getenv('SERVICENOW_PASSWORD', 'admin')

    def is_configured(self):
        return bool(self.enabled and self.instance and self.username and self.password)

    def sync_incident(self, incident, server):
        """
        Transmits incident to ServiceNow Table API (POST /api/now/table/incident).
        Stores the returned ServiceNow ticket ID into `incidents.external_reference_id`.
        """
        if not incident:
            return False, "Invalid incident object", None

        # Priority mapping to ServiceNow Urgency / Impact
        urgency_map = {'Critical': '1', 'High': '2', 'Medium': '3', 'Low': '4'}
        snow_urgency = urgency_map.get(incident.priority, '2')

        snow_payload = {
            'short_description': f"[{incident.incident_number}] {incident.short_description}",
            'description': incident.detailed_description,
            'urgency': snow_urgency,
            'impact': snow_urgency,
            'category': 'Hardware' if 'Storage' in incident.category or 'Compute' in incident.category else 'Network',
            'correlation_id': incident.incident_number,
            'work_notes': f"Synchronized from PulseGuard ITSM for monitored server '{server.server_name}' ({server.ip_address})."
        }

        # If live ServiceNow integration is disabled or credentials unconfigured, use resilient simulator
        if not self.is_configured():
            mock_sys_id = f"INC00{incident.id + 10452}"
            logger.info(f"ServiceNow simulation active. Synchronized {incident.incident_number} -> {mock_sys_id}.")
            execute_query("""
                UPDATE incidents
                SET external_reference_id = %s
                WHERE id = %s
            """, (mock_sys_id, incident.id), commit=True)
            return True, "Synchronized to ServiceNow (Simulation Mode)", mock_sys_id

        # Live REST API Call
        url = f"https://{self.instance}.service-now.com/api/now/table/incident"
        try:
            response = requests.post(
                url,
                json=snow_payload,
                auth=(self.username, self.password),
                headers={'Content-Type': 'application/json', 'Accept': 'application/json'},
                timeout=10
            )
            if response.status_code in (200, 201):
                data = response.json()
                snow_number = data.get('result', {}).get('number') or data.get('result', {}).get('sys_id')
                execute_query("""
                    UPDATE incidents
                    SET external_reference_id = %s
                    WHERE id = %s
                """, (snow_number, incident.id), commit=True)
                logger.info(f"Successfully synced {incident.incident_number} to ServiceNow: {snow_number}")
                return True, f"Synchronized to ServiceNow: {snow_number}", snow_number
            else:
                err_msg = f"ServiceNow API returned HTTP {response.status_code}: {response.text[:150]}"
                logger.warning(err_msg)
                return False, err_msg, None
        except Exception as e:
            err_msg = f"ServiceNow connection failure: {e}"
            logger.error(err_msg)
            return False, err_msg, None
