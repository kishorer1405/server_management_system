import os
import sys
import unittest
import json
from datetime import datetime

# Ensure project root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import create_app
from database.connection import execute_query
from app.models.server import Server
from app.models.metric import ServerMetric
from app.services.server_service import ServerService
from agent.agent import get_system_metrics

class Stage2TestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app('testing')
        self.app.config['TESTING'] = True
        self.app.config['SECRET_KEY'] = 'test-secret-key-stage2'
        self.client = self.app.test_client()

    def test_01_server_registration_and_token_generation(self):
        """Test registering a new server and verifying unique agent token generation"""
        server, errors = ServerService.register_server(
            server_name="test-web-01",
            ip_address="192.168.10.25",
            os_name="Linux Ubuntu 22.04 LTS",
            environment="Production",
            description="Automated unit test web node",
            user_id=1,
            ip="127.0.0.1"
        )
        self.assertIsNone(errors)
        self.assertIsNotNone(server)
        self.assertEqual(server.server_name, "test-web-01")
        self.assertEqual(server.ip_address, "192.168.10.25")
        self.assertEqual(server.environment, "Production")
        self.assertTrue(server.is_active)
        self.assertIsNotNone(server.agent_token)
        self.assertEqual(len(server.agent_token), 64)  # 32 bytes hex

        # Check lookup by token
        fetched = Server.get_by_token(server.agent_token)
        self.assertIsNotNone(fetched)
        self.assertEqual(fetched.id, server.id)

        # Cleanup test server
        Server.delete(server.id)

    def test_02_server_ip_validation(self):
        """Test server IP address format validation"""
        server, errors = ServerService.register_server(
            server_name="bad-ip-server",
            ip_address="999.999.999.999",  # Invalid IP
            os_name="Linux Ubuntu",
            environment="Production",
            description="Testing invalid IP",
            user_id=1
        )
        self.assertIsNone(server)
        self.assertIsNotNone(errors)
        self.assertTrue(any("valid IPv4" in e for e in errors))

    def test_03_server_rbac_restrictions(self):
        """Test that technicians cannot register or delete servers (HTTP 403)"""
        # Login as technician
        self.client.post('/login', data={'identifier': 'tech_alex', 'password': 'Tech@123'})

        # Technician can view servers list
        res = self.client.get('/servers')
        self.assertEqual(res.status_code, 200)

        # Technician blocked from GET /servers/create
        res = self.client.get('/servers/create')
        self.assertEqual(res.status_code, 403)

        # Technician blocked from POST /servers/create
        res = self.client.post('/servers/create', data={
            'server_name': 'unauthorized-node',
            'ip_address': '10.0.0.99',
            'environment': 'Development'
        })
        self.assertEqual(res.status_code, 403)

    def test_04_admin_server_creation_and_lifecycle(self):
        """Test Admin can create, view, edit, regenerate token, and delete server"""
        # Login as Admin
        self.client.post('/login', data={'identifier': 'admin', 'password': 'Admin@123'})

        # 1. Create Server via form POST
        res = self.client.post('/servers/create', data={
            'server_name': 'lifecycle-node-01',
            'ip_address': '172.16.0.45',
            'os': 'Linux Ubuntu 22.04 LTS',
            'environment': 'Testing',
            'description': 'Server lifecycle validation'
        }, follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'lifecycle-node-01', res.data)

        # Fetch created server from DB
        row = execute_query("SELECT id, agent_token FROM servers WHERE server_name = 'lifecycle-node-01'", fetchone=True)
        self.assertIsNotNone(row)
        server_id = row['id']
        old_token = row['agent_token']

        # 2. View Server Detail
        res = self.client.get(f'/servers/{server_id}')
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'Monitoring Agent Setup Instructions', res.data)

        # 3. Edit Server
        res = self.client.post(f'/servers/{server_id}/edit', data={
            'server_name': 'lifecycle-node-01-renamed',
            'ip_address': '172.16.0.46',
            'os': 'Linux Ubuntu 22.04 LTS',
            'environment': 'Production',
            'description': 'Updated description',
            'monitoring_status': 'Active'
        }, follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertIn(b'lifecycle-node-01-renamed', res.data)

        # 4. Regenerate Token
        res = self.client.post(f'/servers/{server_id}/regenerate-token', follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        new_row = execute_query("SELECT agent_token FROM servers WHERE id = %s", (server_id,), fetchone=True)
        self.assertNotEqual(old_token, new_row['agent_token'])

        # 5. Delete Server
        res = self.client.post(f'/servers/{server_id}/delete', follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        deleted_row = execute_query("SELECT id FROM servers WHERE id = %s", (server_id,), fetchone=True)
        self.assertIsNone(deleted_row)

    def test_05_api_metrics_ingestion_and_authentication(self):
        """Test /api/v1/metrics endpoint authentication and payload validation"""
        # Create a test server
        server = Server.create(
            server_name="metric-ingest-node",
            ip_address="10.10.10.10",
            os_name="Linux Ubuntu",
            environment="Production",
            description="Testing API ingestion",
            created_by=1
        )
        token = server.agent_token

        # 1. Reject without token
        res = self.client.post('/api/v1/metrics', json={'cpu_percent': 45.0})
        self.assertEqual(res.status_code, 401)

        # 2. Reject with invalid token
        res = self.client.post('/api/v1/metrics', headers={'X-Server-Token': 'invalid-token-1234'}, json={'cpu_percent': 45.0})
        self.assertEqual(res.status_code, 401)

        # 3. Reject incomplete payload
        res = self.client.post('/api/v1/metrics', headers={'X-Server-Token': token}, json={'cpu_percent': 45.0})
        self.assertEqual(res.status_code, 400)
        self.assertIn('Missing required metric field', res.get_json()['message'])

        # 4. Accept complete valid payload
        valid_payload = {
            'cpu_percent': 24.5,
            'ram_percent': 58.2,
            'ram_total_mb': 16384.0,
            'ram_used_mb': 9535.5,
            'ram_free_mb': 6848.5,
            'disk_percent': 42.1,
            'disk_total_gb': 250.0,
            'disk_used_gb': 105.25,
            'disk_free_gb': 144.75,
            'uptime_seconds': 360000,
            'hostname': 'metric-ingest-node'
        }

        res = self.client.post('/api/v1/metrics', headers={'X-Server-Token': token}, json=valid_payload)
        self.assertEqual(res.status_code, 201)
        resp_data = res.get_json()
        self.assertEqual(resp_data['status'], 'success')
        self.assertEqual(resp_data['data']['server_name'], 'metric-ingest-node')

        # 5. Verify database storage in server_metrics
        latest_metric = ServerMetric.get_latest_for_server(server.id)
        self.assertIsNotNone(latest_metric)
        self.assertAlmostEqual(latest_metric.cpu_percent, 24.5, places=1)
        self.assertAlmostEqual(latest_metric.ram_percent, 58.2, places=1)
        self.assertAlmostEqual(latest_metric.disk_percent, 42.1, places=1)
        self.assertEqual(latest_metric.uptime_seconds, 360000)

        # 6. Verify server heartbeat updated
        updated_server = Server.get_by_id(server.id)
        self.assertIsNotNone(updated_server.last_heartbeat)
        self.assertEqual(updated_server.health_status, 'Healthy')

        # 7. Verify API polling endpoints
        latest_res = self.client.get(f'/api/v1/servers/{server.id}/metrics/latest')
        self.assertEqual(latest_res.status_code, 200)
        latest_json = latest_res.get_json()
        self.assertEqual(latest_json['status'], 'success')
        self.assertAlmostEqual(latest_json['metrics']['cpu_percent'], 24.5, places=1)

        history_res = self.client.get(f'/api/v1/servers/{server.id}/metrics/history?limit=10')
        self.assertEqual(history_res.status_code, 200)
        history_json = history_res.get_json()
        self.assertEqual(history_json['count'], 1)

        # Cleanup
        Server.delete(server.id)

    def test_06_psutil_agent_collector_function(self):
        """Test agent.py get_system_metrics() collects valid psutil data"""
        metrics = get_system_metrics()
        self.assertIn('cpu_percent', metrics)
        self.assertIn('ram_percent', metrics)
        self.assertIn('ram_total_mb', metrics)
        self.assertIn('disk_percent', metrics)
        self.assertIn('uptime_seconds', metrics)
        self.assertIn('hostname', metrics)

        # Verify realistic metric ranges
        self.assertGreaterEqual(metrics['cpu_percent'], 0.0)
        self.assertLessEqual(metrics['cpu_percent'], 100.0)
        self.assertGreaterEqual(metrics['ram_percent'], 0.0)
        self.assertLessEqual(metrics['ram_percent'], 100.0)
        self.assertGreater(metrics['ram_total_mb'], 0)
        self.assertGreaterEqual(metrics['disk_percent'], 0.0)
        self.assertLessEqual(metrics['disk_percent'], 100.0)
        self.assertGreater(metrics['uptime_seconds'], 0)

        # Feed real psutil metrics to API endpoint
        server = Server.create(
            server_name="real-agent-node",
            ip_address="127.0.0.1",
            os_name="Host OS",
            environment="Testing",
            description="Real psutil metrics test",
            created_by=1
        )
        res = self.client.post(
            '/api/v1/metrics',
            headers={'X-Server-Token': server.agent_token},
            json=metrics
        )
        self.assertEqual(res.status_code, 201)

        # Cleanup
        Server.delete(server.id)

if __name__ == '__main__':
    unittest.main(verbosity=2)
