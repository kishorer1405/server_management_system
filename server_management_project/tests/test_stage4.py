import os
import sys
import unittest

# Ensure project root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import create_app
from database.connection import execute_query
from app.models.server import Server
from app.models.alert import Alert
from app.models.incident import Incident, IncidentNote
from app.models.user import User
from app.services.incident_service import IncidentService
from app.services.alert_service import AlertService

class Stage4TestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app('testing')
        self.app.config['TESTING'] = True
        self.app.config['SECRET_KEY'] = 'test-secret-key-stage4'
        self.client = self.app.test_client()

    def test_01_auto_incident_creation_from_critical_alert(self):
        """Test Critical alert automatically converts into an ITSM incident (INC1001 format)"""
        server = Server.create(
            server_name="inc-auto-node-01",
            ip_address="10.200.1.10",
            os_name="Linux Ubuntu",
            environment="Production",
            description="Testing automated incident conversion",
            created_by=1
        )

        # Ingest Critical CPU metric (95% > 90% critical threshold)
        payload = {
            'cpu_percent': 95.5,
            'ram_percent': 50.0,
            'ram_total_mb': 16384.0,
            'ram_used_mb': 8192.0,
            'ram_free_mb': 8192.0,
            'disk_percent': 40.0,
            'disk_total_gb': 200.0,
            'disk_used_gb': 80.0,
            'disk_free_gb': 120.0,
            'uptime_seconds': 50000,
            'hostname': 'inc-auto-node-01'
        }

        res = self.client.post('/api/v1/metrics', headers={'X-Server-Token': server.agent_token}, json=payload)
        self.assertEqual(res.status_code, 201)

        # 1. Verify Alert was created
        alert = Alert.get_active_alert(server.id, 'CPU')
        self.assertIsNotNone(alert)
        self.assertEqual(alert.severity, 'Critical')

        # 2. Verify Incident was automatically generated
        incident = Incident.get_active_for_alert(alert.id)
        self.assertIsNotNone(incident)
        self.assertTrue(incident.incident_number.startswith("INC"))
        self.assertEqual(incident.server_id, server.id)
        self.assertEqual(incident.priority, 'Critical')
        self.assertEqual(incident.status, 'New')
        self.assertIn("95.5%", incident.short_description)

        # 3. Verify initial system work note was created
        notes = IncidentNote.get_for_incident(incident.id)
        self.assertGreaterEqual(len(notes), 1)
        self.assertIn("Incident created from Critical Alert", notes[-1].note)

        # Cleanup
        Server.delete(server.id)

    def test_02_incident_deduplication(self):
        """Test that repeated critical metric submissions do not spawn duplicate incidents"""
        server = Server.create(
            server_name="inc-dedup-node",
            ip_address="10.200.1.20",
            os_name="Linux Ubuntu",
            environment="Production",
            description="Testing incident deduplication",
            created_by=1
        )

        payload = {
            'cpu_percent': 94.0,
            'ram_percent': 40.0,
            'ram_total_mb': 8192.0,
            'ram_used_mb': 3276.8,
            'ram_free_mb': 4915.2,
            'disk_percent': 30.0,
            'disk_total_gb': 100.0,
            'disk_used_gb': 30.0,
            'disk_free_gb': 70.0,
            'uptime_seconds': 12000,
            'hostname': 'inc-dedup-node'
        }

        # 1. First submission
        self.client.post('/api/v1/metrics', headers={'X-Server-Token': server.agent_token}, json=payload)

        # 2. Second submission with higher CPU
        payload['cpu_percent'] = 98.2
        self.client.post('/api/v1/metrics', headers={'X-Server-Token': server.agent_token}, json=payload)

        # 3. Third submission
        payload['cpu_percent'] = 97.0
        self.client.post('/api/v1/metrics', headers={'X-Server-Token': server.agent_token}, json=payload)

        # Count total incidents created for this server
        row = execute_query(
            "SELECT COUNT(*) AS total_inc FROM incidents WHERE server_id = %s",
            (server.id,), fetchone=True
        )
        self.assertEqual(row['total_inc'], 1)

        Server.delete(server.id)

    def test_03_technician_assignment_and_work_notes(self):
        """Test incident assignment, adding investigation work notes, and status updates"""
        server = Server.create(
            server_name="inc-work-node",
            ip_address="10.200.1.30",
            os_name="Linux Ubuntu",
            environment="Testing",
            description="Testing workflow",
            created_by=1
        )
        alert = Alert.create(server.id, 'DISK', 96.0, 95.0, 'Critical', 'Disk exceeded 95%')
        incident = IncidentService.convert_alert_to_incident(alert, server)
        self.assertIsNotNone(incident)

        # 1. Admin assigns incident to technician (tech_alex)
        tech = User.get_by_username('tech_alex')
        self.assertIsNotNone(tech)

        updated_inc, err = IncidentService.assign_incident(
            incident_id=incident.id,
            technician_id=tech.id,
            assigned_by_user_id=1
        )
        self.assertIsNone(err)
        self.assertEqual(updated_inc.assigned_to, tech.id)
        self.assertEqual(updated_inc.status, 'Assigned')

        # 2. Technician adds investigation work note
        note_id, err = IncidentService.add_work_note(
            incident_id=incident.id,
            note_text="Investigating disk usage. Checked /var/log directory, found runaway rotated log files.",
            user_id=tech.id
        )
        self.assertIsNone(err)
        self.assertIsNotNone(note_id)

        # 3. Technician updates status to 'In Progress'
        updated_inc, err = IncidentService.update_status(
            incident_id=incident.id,
            new_status='In Progress',
            user_id=tech.id
        )
        self.assertIsNone(err)
        self.assertEqual(updated_inc.status, 'In Progress')

        # Verify notes timeline contains assignment and work notes
        notes = IncidentNote.get_for_incident(incident.id)
        self.assertGreaterEqual(len(notes), 3)

        Server.delete(server.id)

    def test_04_incident_resolution_workflow(self):
        """Test resolving an incident with resolution notes"""
        server = Server.create(
            server_name="inc-resolve-node",
            ip_address="10.200.1.40",
            os_name="Linux Ubuntu",
            environment="Production",
            description="Testing resolution",
            created_by=1
        )
        alert = Alert.create(server.id, 'CPU', 93.0, 90.0, 'Critical', 'CPU exceeded 90%')
        incident = IncidentService.convert_alert_to_incident(alert, server)

        tech = User.get_by_username('tech_alex')

        # Resolve incident
        resolution_text = "Identified rogue background process PID 4412 consuming CPU. Terminated process and verified utilization dropped to 14%."
        resolved_inc, err = IncidentService.resolve_incident(
            incident_id=incident.id,
            resolution_notes=resolution_text,
            user_id=tech.id
        )
        self.assertIsNone(err)
        self.assertEqual(resolved_inc.status, 'Resolved')
        self.assertEqual(resolved_inc.resolution_notes, resolution_text)
        self.assertIsNotNone(resolved_inc.resolved_at)

        Server.delete(server.id)

    def test_05_incident_routes_and_rbac(self):
        """Test incident web routes: access, self-assignment, adding notes, resolving"""
        server = Server.create(
            server_name="inc-route-node",
            ip_address="10.200.1.50",
            os_name="Linux Ubuntu",
            environment="Testing",
            description="Testing web routes",
            created_by=1
        )
        alert = Alert.create(server.id, 'RAM', 92.0, 90.0, 'Critical', 'RAM exceeded 90%')
        incident = IncidentService.convert_alert_to_incident(alert, server)

        # Login as Technician (tech_alex)
        self.client.post('/login', data={'identifier': 'tech_alex', 'password': 'Tech@123'})

        # 1. View incident detail page
        res = self.client.get(f'/incidents/{incident.id}')
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'Investigation Workbench', res.data)
        self.assertIn(b'Live Target Server Telemetry', res.data)

        # 2. Self-assign incident
        res = self.client.post(f'/incidents/{incident.id}/assign', follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        updated_inc = Incident.get_by_id(incident.id)
        self.assertIsNotNone(updated_inc.assigned_to)

        # 3. Add work note via POST route
        res = self.client.post(f'/incidents/{incident.id}/notes', data={
            'note_text': 'Technician logged in to investigate RAM usage via htop.'
        }, follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'Technician logged in to investigate', res.data)

        # 4. Resolve incident via POST route
        res = self.client.post(f'/incidents/{incident.id}/resolve', data={
            'resolution_notes': 'Restarted Java service with optimized heap limits. Memory stabilized.'
        }, follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'resolved and closed successfully', res.data)

        Server.delete(server.id)

if __name__ == '__main__':
    unittest.main(verbosity=2)
