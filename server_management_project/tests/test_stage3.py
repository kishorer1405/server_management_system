import os
import sys
import unittest
from datetime import datetime, timedelta

# Ensure project root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import create_app
from database.connection import execute_query
from app.models.server import Server
from app.models.alert import Alert
from app.models.threshold import Threshold
from app.services.threshold_service import ThresholdService
from app.services.alert_service import AlertService
from app.monitoring.heartbeat import check_server_heartbeats

class Stage3TestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app('testing')
        self.app.config['TESTING'] = True
        self.app.config['SECRET_KEY'] = 'test-secret-key-stage3'
        self.client = self.app.test_client()

    def test_01_threshold_validation_and_global_update(self):
        """Test threshold validation logic and saving global values"""
        # Invalid: warning >= critical
        valid, err = ThresholdService.validate_threshold_values(90.0, 70.0)
        self.assertFalse(valid)
        self.assertIn("greater than", err)

        # Invalid: out of bounds
        valid, err = ThresholdService.validate_threshold_values(-5.0, 105.0)
        self.assertFalse(valid)

        # Valid global update
        success, err = ThresholdService.update_global_thresholds(
            cpu_warn=72.0, cpu_crit=92.0,
            ram_warn=78.0, ram_crit=91.0,
            disk_warn=82.0, disk_crit=96.0,
            user_id=1
        )
        self.assertTrue(success)
        self.assertIsNone(err)

        globals_dict = Threshold.get_global_thresholds()
        self.assertEqual(globals_dict['CPU']['warning'], 72.0)
        self.assertEqual(globals_dict['CPU']['critical'], 92.0)

        # Reset back to standard ITSM baseline
        ThresholdService.update_global_thresholds(70.0, 90.0, 75.0, 90.0, 80.0, 95.0, user_id=1)

    def test_02_server_specific_threshold_overrides(self):
        """Test setting and deleting server-specific threshold overrides"""
        server = Server.create(
            server_name="db-highload-01",
            ip_address="10.20.30.40",
            os_name="Linux Ubuntu",
            environment="Production",
            description="Testing custom thresholds",
            created_by=1
        )

        # Global defaults first
        eff = Threshold.get_effective_thresholds(server.id)
        self.assertEqual(eff['CPU']['warning'], 70.0)
        self.assertEqual(eff['CPU']['critical'], 90.0)

        # Set custom CPU override: 85% Warning / 98% Critical
        success, err = ThresholdService.set_server_threshold(server.id, 'CPU', 85.0, 98.0, user_id=1)
        self.assertTrue(success)

        # Verify effective threshold for this server now uses custom values
        eff_custom = Threshold.get_effective_thresholds(server.id)
        self.assertEqual(eff_custom['CPU']['warning'], 85.0)
        self.assertEqual(eff_custom['CPU']['critical'], 98.0)
        self.assertTrue(eff_custom['CPU'].get('is_custom'))

        # Verify other metrics still follow global defaults
        self.assertEqual(eff_custom['RAM']['warning'], 75.0)

        # Delete server override
        ThresholdService.remove_server_threshold(server.id, 'CPU', user_id=1)
        eff_reset = Threshold.get_effective_thresholds(server.id)
        self.assertEqual(eff_reset['CPU']['warning'], 70.0)

        Server.delete(server.id)

    def test_03_alert_generation_and_deduplication(self):
        """Test threshold violation creates alert, and repeated submissions deduplicate"""
        server = Server.create(
            server_name="alert-test-node",
            ip_address="10.50.60.70",
            os_name="Linux Ubuntu",
            environment="Testing",
            description="Alert test node",
            created_by=1
        )
        token = server.agent_token

        # Baseline payload with CPU=94% (exceeds Critical threshold of 90%)
        payload = {
            'cpu_percent': 94.2,
            'ram_percent': 40.0,
            'ram_total_mb': 8192.0,
            'ram_used_mb': 3276.8,
            'ram_free_mb': 4915.2,
            'disk_percent': 30.0,
            'disk_total_gb': 100.0,
            'disk_used_gb': 30.0,
            'disk_free_gb': 70.0,
            'uptime_seconds': 7200,
            'hostname': 'alert-test-node'
        }

        # 1. Ingest metric -> should generate 1 Critical alert
        res = self.client.post('/api/v1/metrics', headers={'X-Server-Token': token}, json=payload)
        self.assertEqual(res.status_code, 201)

        active_alert = Alert.get_active_alert(server.id, 'CPU')
        self.assertIsNotNone(active_alert)
        self.assertEqual(active_alert.severity, 'Critical')
        self.assertAlmostEqual(active_alert.current_value, 94.2, places=1)
        alert_id = active_alert.id

        # Check server health transitioned to Critical
        updated_server = Server.get_by_id(server.id)
        self.assertEqual(updated_server.health_status, 'Critical')

        # 2. Ingest another high reading (CPU=96.5%) -> DEDUPLICATION check
        payload['cpu_percent'] = 96.5
        res = self.client.post('/api/v1/metrics', headers={'X-Server-Token': token}, json=payload)
        self.assertEqual(res.status_code, 201)

        # Check count of active CPU alerts for this server is STILL EXACTLY 1
        active_count_row = execute_query(
            "SELECT COUNT(*) AS cnt FROM alerts WHERE server_id = %s AND metric_type = 'CPU' AND status IN ('Active', 'Acknowledged')",
            (server.id,), fetchone=True
        )
        self.assertEqual(active_count_row['cnt'], 1)

        # Check value updated in place on existing alert
        updated_alert = Alert.get_by_id(alert_id)
        self.assertAlmostEqual(updated_alert.current_value, 96.5, places=1)

        # Cleanup
        Server.delete(server.id)

    def test_04_automatic_recovery_event(self):
        """Test automatic recovery: when metric drops below warning threshold, alert resolves"""
        server = Server.create(
            server_name="recovery-test-node",
            ip_address="10.80.90.100",
            os_name="Linux Ubuntu",
            environment="Testing",
            description="Recovery test node",
            created_by=1
        )
        token = server.agent_token

        # Trigger Warning Alert (RAM = 82% >= 75%)
        payload = {
            'cpu_percent': 25.0,
            'ram_percent': 82.0,
            'ram_total_mb': 8192.0,
            'ram_used_mb': 6717.4,
            'ram_free_mb': 1474.6,
            'disk_percent': 30.0,
            'disk_total_gb': 100.0,
            'disk_used_gb': 30.0,
            'disk_free_gb': 70.0,
            'uptime_seconds': 10000,
            'hostname': 'recovery-test-node'
        }
        res = self.client.post('/api/v1/metrics', headers={'X-Server-Token': token}, json=payload)
        self.assertEqual(res.status_code, 201)

        alert = Alert.get_active_alert(server.id, 'RAM')
        self.assertIsNotNone(alert)
        self.assertEqual(alert.severity, 'Warning')
        self.assertEqual(alert.status, 'Active')
        alert_id = alert.id

        # Normalize RAM to 45% (below warning 75%) -> RECOVERY
        payload['ram_percent'] = 45.0
        res = self.client.post('/api/v1/metrics', headers={'X-Server-Token': token}, json=payload)
        self.assertEqual(res.status_code, 201)

        # Verify active alert is gone and marked Resolved
        active_after = Alert.get_active_alert(server.id, 'RAM')
        self.assertIsNone(active_after)

        resolved_alert = Alert.get_by_id(alert_id)
        self.assertEqual(resolved_alert.status, 'Resolved')
        self.assertIsNotNone(resolved_alert.resolved_at)

        # Check server health returned to Healthy
        updated_server = Server.get_by_id(server.id)
        self.assertEqual(updated_server.health_status, 'Healthy')

        Server.delete(server.id)

    def test_05_heartbeat_timeout_offline_detection(self):
        """Test heartbeat scanner detects timed-out server and generates Critical AVAILABILITY alert"""
        # Create server with old heartbeat timestamp (200 seconds ago > 90s timeout)
        old_time = (datetime.now() - timedelta(seconds=200)).strftime('%Y-%m-%d %H:%M:%S')
        server = Server.create(
            server_name="offline-probe-node",
            ip_address="10.99.99.99",
            os_name="Linux Ubuntu",
            environment="Production",
            description="Offline detection test node",
            created_by=1
        )
        execute_query("UPDATE servers SET last_heartbeat = %s, health_status = 'Healthy' WHERE id = %s", (old_time, server.id), commit=True)

        # Run heartbeat check
        result = check_server_heartbeats()
        self.assertGreaterEqual(result['offline'], 1)

        # Verify server marked Offline in DB
        updated_server = Server.get_by_id(server.id)
        self.assertEqual(updated_server.health_status, 'Offline')

        # Verify Critical AVAILABILITY alert created
        avail_alert = Alert.get_active_alert(server.id, 'AVAILABILITY')
        self.assertIsNotNone(avail_alert)
        self.assertEqual(avail_alert.severity, 'Critical')
        self.assertIn("heartbeat timed out", avail_alert.description)

        # Now simulate agent resuming metrics submission (server comes back online)
        payload = {
            'cpu_percent': 20.0,
            'ram_percent': 30.0,
            'ram_total_mb': 4096.0,
            'ram_used_mb': 1228.8,
            'ram_free_mb': 2867.2,
            'disk_percent': 25.0,
            'disk_total_gb': 50.0,
            'disk_used_gb': 12.5,
            'disk_free_gb': 37.5,
            'uptime_seconds': 500,
            'hostname': 'offline-probe-node'
        }
        res = self.client.post('/api/v1/metrics', headers={'X-Server-Token': server.agent_token}, json=payload)
        self.assertEqual(res.status_code, 201)

        # AVAILABILITY alert should now be automatically resolved
        avail_after = Alert.get_active_alert(server.id, 'AVAILABILITY')
        self.assertIsNone(avail_after)

        resumed_server = Server.get_by_id(server.id)
        self.assertEqual(resumed_server.health_status, 'Healthy')

        Server.delete(server.id)

    def test_06_alert_acknowledgment_and_manual_resolution_routes(self):
        """Test alert acknowledgment and manual resolution via web endpoints"""
        server = Server.create(
            server_name="ack-test-node",
            ip_address="10.11.12.13",
            os_name="Linux Ubuntu",
            environment="Testing",
            description="Testing ack and resolve routes",
            created_by=1
        )
        alert = Alert.create(
            server_id=server.id,
            metric_type='CPU',
            current_value=95.0,
            threshold_value=90.0,
            severity='Critical',
            description='Test critical CPU alert'
        )

        # Login as Technician
        self.client.post('/login', data={'identifier': 'tech_alex', 'password': 'Tech@123'})

        # 1. Acknowledge alert
        res = self.client.post(f'/alerts/{alert.id}/acknowledge', follow_redirects=True)
        self.assertEqual(res.status_code, 200)

        updated = Alert.get_by_id(alert.id)
        self.assertEqual(updated.status, 'Acknowledged')

        # 2. Resolve alert manually
        res = self.client.post(f'/alerts/{alert.id}/resolve', follow_redirects=True)
        self.assertEqual(res.status_code, 200)

        resolved = Alert.get_by_id(alert.id)
        self.assertEqual(resolved.status, 'Resolved')
        self.assertIsNotNone(resolved.resolved_at)

        Server.delete(server.id)

if __name__ == '__main__':
    unittest.main(verbosity=2)
