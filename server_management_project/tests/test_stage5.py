import os
import sys
import unittest

# Ensure project root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import create_app
from database.connection import execute_query
from app.models.server import Server
from app.models.alert import Alert
from app.models.incident import Incident
from app.models.metric import ServerMetric
from app.services.report_service import ReportService
from app.integrations.cloudwatch import CloudWatchIntegration
from app.integrations.servicenow import ServiceNowIntegration

class Stage5TestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app('testing')
        self.app.config['TESTING'] = True
        self.app.config['SECRET_KEY'] = 'test-secret-key-stage5'
        self.client = self.app.test_client()

    def test_01_dashboard_stats_api(self):
        """Test /api/v1/dashboard/stats returns real-time KPI numbers for live polling"""
        res = self.client.get('/api/v1/dashboard/stats')
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data['status'], 'success')
        self.assertIn('total_servers', data['data'])
        self.assertIn('online_servers', data['data'])
        self.assertIn('offline_servers', data['data'])
        self.assertIn('warning_alerts', data['data'])
        self.assertIn('critical_alerts', data['data'])
        self.assertIn('open_incidents', data['data'])
        self.assertIn('resolved_incidents', data['data'])

    def test_02_dashboard_charts_api(self):
        """Test /api/v1/dashboard/charts returns structured Chart.js datasets"""
        res = self.client.get('/api/v1/dashboard/charts')
        self.assertEqual(res.status_code, 200)
        charts = res.get_json()['charts']
        self.assertIn('health_distribution', charts)
        self.assertIn('alert_severity', charts)
        self.assertIn('incident_status', charts)
        self.assertIn('metrics_trend', charts)

        # Verify dataset arrays
        self.assertEqual(len(charts['health_distribution']['labels']), 4)
        self.assertEqual(len(charts['health_distribution']['data']), 4)
        self.assertEqual(len(charts['alert_severity']['labels']), 2)
        self.assertEqual(len(charts['incident_status']['labels']), 5)

    def test_03_report_service_queries(self):
        """Test report data retrieval for performance, alerts, incidents, and availability"""
        # Create server with metric and alert
        server = Server.create("report-test-node", "10.150.1.1", "Linux", "Production", "Reports test", 1)
        ServerMetric.save(server.id, 45.0, 50.0, 8192, 4096, 4096, 30.0, 100, 30, 70, 3600)
        alert = Alert.create(server.id, 'CPU', 75.0, 70.0, 'Warning', 'Warning CPU')

        # 1. Performance Report
        perf = ReportService.get_performance_report(server_id=server.id)
        self.assertGreaterEqual(len(perf), 1)
        self.assertEqual(perf[0]['server_name'], 'report-test-node')

        # 2. Alert History Report
        alerts = ReportService.get_alert_history_report(server_id=server.id)
        self.assertGreaterEqual(len(alerts), 1)

        # 3. Availability Report
        avail = ReportService.get_availability_report()
        self.assertGreaterEqual(len(avail), 1)

        Server.delete(server.id)

    def test_04_csv_export_endpoint(self):
        """Test CSV export returns proper text/csv MIME type and file attachment header"""
        self.client.post('/login', data={'identifier': 'admin', 'password': 'Admin@123'})

        # Export performance CSV
        res = self.client.get('/reports/export?type=performance')
        self.assertEqual(res.status_code, 200)
        self.assertIn('text/csv', res.headers.get('Content-Type'))
        self.assertIn('attachment', res.headers.get('Content-Disposition'))
        self.assertIn('pulseguard_performance_report', res.headers.get('Content-Disposition'))
        self.assertIn(b'Record ID,Server Name,IP Address', res.data)

        # Export alerts CSV
        res_alerts = self.client.get('/reports/export?type=alerts')
        self.assertEqual(res_alerts.status_code, 200)
        self.assertIn(b'Alert ID,Server Name,IP Address', res_alerts.data)

        # Export incidents CSV
        res_inc = self.client.get('/reports/export?type=incidents')
        self.assertEqual(res_inc.status_code, 200)
        self.assertIn(b'Incident #,Server Name,IP Address', res_inc.data)

    def test_05_cloudwatch_integration_adapter(self):
        """Test AWS CloudWatch integration adapter metrics retrieval and mapping"""
        cw = CloudWatchIntegration()
        # Even without AWS keys configured, adapter provides resilient fallback simulation
        metrics = cw.fetch_metrics('i-0123456789abcdef0', 'CPUUtilization')
        self.assertIsNotNone(metrics)
        self.assertIn('datapoints', metrics)
        self.assertGreaterEqual(len(metrics['datapoints']), 1)

        payload = cw.map_to_pulseguard_payload(metrics)
        self.assertIn('cpu_percent', payload)
        self.assertGreater(payload['cpu_percent'], 0)

    def test_06_servicenow_integration_sync(self):
        """Test ServiceNow Incident API sync persists external ticket ID"""
        server = Server.create("snow-test-node", "10.160.1.1", "Linux", "Production", "SNOW test", 1)
        incident = Incident.create(server.id, None, "Hardware", "ServiceNow sync test", "Details", "Critical")

        snow = ServiceNowIntegration()
        success, msg, ext_id = snow.sync_incident(incident, server)
        self.assertTrue(success)
        self.assertIsNotNone(ext_id)

        # Verify external ID was stored in database
        updated_inc = Incident.get_by_id(incident.id)
        self.assertEqual(updated_inc.external_reference_id, ext_id)

        Server.delete(server.id)

if __name__ == '__main__':
    unittest.main(verbosity=2)
