import os
import sys
import unittest

# Ensure project root is in path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import create_app
from database.connection import execute_query
from app.models.user import User

class Stage1TestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app('testing')
        self.app.config['TESTING'] = True
        self.app.config['SECRET_KEY'] = 'test-secret-key-stage1'
        self.client = self.app.test_client()

    def test_01_database_connectivity_and_tables(self):
        """Test MySQL connection and verify essential tables exist"""
        tables = execute_query("SHOW TABLES;", fetchall=True)
        self.assertIsNotNone(tables)
        table_names = [list(t.values())[0] for t in tables]
        expected_tables = ['users', 'servers', 'server_metrics', 'thresholds', 'alerts', 'incidents', 'incident_notes', 'activity_logs']
        for expected in expected_tables:
            self.assertIn(expected, table_names, f"Expected table {expected} not found in database.")

    def test_02_seed_users_and_credential_verification(self):
        """Test seeded Admin and Technician authentication"""
        admin = User.verify_credentials('admin', 'Admin@123')
        self.assertIsNotNone(admin)
        self.assertEqual(admin.role, 'ADMIN')
        self.assertTrue(admin.is_admin)

        tech = User.verify_credentials('tech_alex', 'Tech@123')
        self.assertIsNotNone(tech)
        self.assertEqual(tech.role, 'TECHNICIAN')
        self.assertTrue(tech.is_technician)

        # Invalid credentials check
        invalid = User.verify_credentials('admin', 'WrongPassword!')
        self.assertIsNone(invalid)

    def test_03_unauthenticated_redirection(self):
        """Test unauthenticated access redirects to login"""
        response = self.client.get('/', follow_redirects=False)
        self.assertEqual(response.status_code, 302)
        self.assertIn('/login', response.headers['Location'])

        response = self.client.get('/admin/dashboard', follow_redirects=False)
        self.assertEqual(response.status_code, 302)
        self.assertIn('/login', response.headers['Location'])

    def test_04_admin_login_and_dashboard_access(self):
        """Test login as ADMIN and access to admin dashboard"""
        response = self.client.post('/login', data={
            'identifier': 'admin',
            'password': 'Admin@123'
        }, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'ITSM Infrastructure Health Dashboard', response.data)
        self.assertIn(b'Total Servers', response.data)
        self.assertIn(b'Online & Healthy', response.data)

    def test_05_technician_login_and_dashboard_access(self):
        """Test login as TECHNICIAN and access to technician workspace"""
        response = self.client.post('/login', data={
            'identifier': 'tech_alex',
            'password': 'Tech@123'
        }, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Technician Incident Response Board', response.data)
        self.assertIn(b'Assigned to Me', response.data)

    def test_06_rbac_technician_blocked_from_admin_dashboard(self):
        """Test RBAC: Technician cannot access Admin Dashboard (HTTP 403)"""
        # First login as technician
        self.client.post('/login', data={
            'identifier': 'tech_alex',
            'password': 'Tech@123'
        })
        # Attempt to access admin dashboard
        response = self.client.get('/admin/dashboard')
        self.assertEqual(response.status_code, 403)
        self.assertIn(b'403', response.data)
        self.assertIn(b'Access Denied', response.data)

    def test_07_logout_clears_session(self):
        """Test logout functionality"""
        self.client.post('/login', data={
            'identifier': 'admin',
            'password': 'Admin@123'
        })
        logout_response = self.client.get('/logout', follow_redirects=True)
        self.assertEqual(logout_response.status_code, 200)
        self.assertIn(b'You have been logged out successfully', logout_response.data)

        # Confirm admin dashboard is inaccessible
        response = self.client.get('/admin/dashboard', follow_redirects=False)
        self.assertEqual(response.status_code, 302)

if __name__ == '__main__':
    unittest.main(verbosity=2)
