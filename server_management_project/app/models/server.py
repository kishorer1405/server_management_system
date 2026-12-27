import secrets
from datetime import datetime
from database.connection import execute_query

class Server:
    def __init__(self, id, server_name, ip_address, os, environment, description,
                 agent_token, monitoring_status='Active', health_status='Offline',
                 last_heartbeat=None, is_active=True, created_by=None,
                 created_at=None, updated_at=None):
        self.id = id
        self.server_name = server_name
        self.ip_address = ip_address
        self.os = os
        self.environment = environment
        self.description = description
        self.agent_token = agent_token
        self.monitoring_status = monitoring_status
        self.health_status = health_status
        self.last_heartbeat = last_heartbeat
        self.is_active = bool(is_active)
        self.created_by = created_by
        self.created_at = created_at
        self.updated_at = updated_at

    @staticmethod
    def from_row(row):
        if not row:
            return None
        return Server(
            id=row['id'],
            server_name=row['server_name'],
            ip_address=row['ip_address'],
            os=row.get('os', 'Linux Ubuntu'),
            environment=row['environment'],
            description=row.get('description'),
            agent_token=row['agent_token'],
            monitoring_status=row.get('monitoring_status', 'Active'),
            health_status=row.get('health_status', 'Offline'),
            last_heartbeat=row.get('last_heartbeat'),
            is_active=row.get('is_active', 1),
            created_by=row.get('created_by'),
            created_at=row.get('created_at'),
            updated_at=row.get('updated_at')
        )

    @classmethod
    def get_by_id(cls, server_id):
        row = execute_query("SELECT * FROM servers WHERE id = %s", (server_id,), fetchone=True)
        return cls.from_row(row)

    @classmethod
    def get_by_token(cls, token):
        if not token:
            return None
        row = execute_query("SELECT * FROM servers WHERE agent_token = %s", (token,), fetchone=True)
        return cls.from_row(row)

    @classmethod
    def get_all(cls, include_inactive=True, environment=None, search=None):
        query = "SELECT s.*, u.full_name AS creator_name FROM servers s LEFT JOIN users u ON s.created_by = u.id WHERE 1=1"
        params = []
        if not include_inactive:
            query += " AND s.is_active = 1"
        if environment:
            query += " AND s.environment = %s"
            params.append(environment)
        if search:
            query += " AND (s.server_name LIKE %s OR s.ip_address LIKE %s OR s.description LIKE %s)"
            wildcard = f"%{search}%"
            params.extend([wildcard, wildcard, wildcard])
        query += " ORDER BY s.created_at DESC"
        rows = execute_query(query, tuple(params), fetchall=True)
        return [cls.from_row(r) for r in rows] if rows else []

    @classmethod
    def create(cls, server_name, ip_address, os_name, environment, description, created_by, monitoring_status='Active'):
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        token = secrets.token_hex(32)
        server_id = execute_query("""
            INSERT INTO servers (server_name, ip_address, os, environment, description, agent_token,
                                monitoring_status, health_status, last_heartbeat, is_active, created_by, created_at, updated_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, 'Offline', NULL, 1, %s, %s, %s)
        """, (server_name, ip_address, os_name, environment, description, token, monitoring_status, created_by, now, now), commit=True)
        return cls.get_by_id(server_id)

    @classmethod
    def update(cls, server_id, server_name, ip_address, os_name, environment, description, monitoring_status):
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        execute_query("""
            UPDATE servers
            SET server_name = %s, ip_address = %s, os = %s, environment = %s,
                description = %s, monitoring_status = %s, updated_at = %s
            WHERE id = %s
        """, (server_name, ip_address, os_name, environment, description, monitoring_status, now, server_id), commit=True)
        return cls.get_by_id(server_id)

    @classmethod
    def toggle_active(cls, server_id, is_active):
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        new_status = 1 if is_active else 0
        new_monitoring = 'Active' if is_active else 'Inactive'
        execute_query("""
            UPDATE servers
            SET is_active = %s, monitoring_status = %s, updated_at = %s
            WHERE id = %s
        """, (new_status, new_monitoring, now, server_id), commit=True)
        return cls.get_by_id(server_id)

    @classmethod
    def regenerate_token(cls, server_id):
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        new_token = secrets.token_hex(32)
        execute_query("""
            UPDATE servers
            SET agent_token = %s, updated_at = %s
            WHERE id = %s
        """, (new_token, now, server_id), commit=True)
        return new_token

    @classmethod
    def update_heartbeat(cls, server_id, health_status='Healthy'):
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        execute_query("""
            UPDATE servers
            SET last_heartbeat = %s, health_status = %s, updated_at = %s
            WHERE id = %s
        """, (now, health_status, now, server_id), commit=True)

    @classmethod
    def delete(cls, server_id):
        execute_query("DELETE FROM servers WHERE id = %s", (server_id,), commit=True)
        return True

    def to_dict(self):
        return {
            'id': self.id,
            'server_name': self.server_name,
            'ip_address': self.ip_address,
            'os': self.os,
            'environment': self.environment,
            'description': self.description,
            'agent_token': self.agent_token,
            'monitoring_status': self.monitoring_status,
            'health_status': self.health_status,
            'last_heartbeat': self.last_heartbeat.strftime('%Y-%m-%d %H:%M:%S') if self.last_heartbeat and hasattr(self.last_heartbeat, 'strftime') else str(self.last_heartbeat),
            'is_active': self.is_active,
            'created_by': self.created_by,
            'created_at': str(self.created_at),
            'updated_at': str(self.updated_at)
        }
