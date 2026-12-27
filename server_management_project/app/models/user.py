from datetime import datetime
from werkzeug.security import check_password_hash, generate_password_hash
from database.connection import execute_query

class User:
    def __init__(self, id, username, email, full_name, role, is_active=True, created_at=None, updated_at=None):
        self.id = id
        self.username = username
        self.email = email
        self.full_name = full_name
        self.role = role
        self.is_active = bool(is_active)
        self.created_at = created_at
        self.updated_at = updated_at

    @property
    def is_admin(self):
        return self.role == 'ADMIN'

    @property
    def is_technician(self):
        return self.role == 'TECHNICIAN'

    @staticmethod
    def from_row(row):
        if not row:
            return None
        return User(
            id=row['id'],
            username=row['username'],
            email=row['email'],
            full_name=row['full_name'],
            role=row['role'],
            is_active=row.get('is_active', 1),
            created_at=row.get('created_at'),
            updated_at=row.get('updated_at')
        )

    @classmethod
    def get_by_id(cls, user_id):
        row = execute_query("SELECT * FROM users WHERE id = %s", (user_id,), fetchone=True)
        return cls.from_row(row)

    @classmethod
    def get_by_username(cls, username):
        row = execute_query("SELECT * FROM users WHERE username = %s", (username,), fetchone=True)
        return cls.from_row(row)

    @classmethod
    def get_by_username_or_email(cls, identifier):
        row = execute_query(
            "SELECT * FROM users WHERE username = %s OR email = %s",
            (identifier, identifier),
            fetchone=True
        )
        return cls.from_row(row)

    @classmethod
    def verify_credentials(cls, identifier, password):
        row = execute_query(
            "SELECT * FROM users WHERE (username = %s OR email = %s) AND is_active = 1",
            (identifier, identifier),
            fetchone=True
        )
        if row and check_password_hash(row['password_hash'], password):
            return cls.from_row(row)
        return None

    @classmethod
    def create(cls, username, email, password, full_name, role='TECHNICIAN'):
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        pwd_hash = generate_password_hash(password)
        user_id = execute_query("""
            INSERT INTO users (username, email, password_hash, full_name, role, is_active, created_at, updated_at)
            VALUES (%s, %s, %s, %s, %s, 1, %s, %s)
        """, (username, email, pwd_hash, full_name, role, now, now), commit=True)
        return cls.get_by_id(user_id)

    @classmethod
    def get_all_technicians(cls):
        rows = execute_query(
            "SELECT id, username, email, full_name, role, is_active FROM users WHERE role = 'TECHNICIAN' ORDER BY full_name ASC",
            fetchall=True
        )
        return [cls.from_row(r) for r in rows] if rows else []

    @classmethod
    def get_all_users(cls):
        rows = execute_query(
            "SELECT id, username, email, full_name, role, is_active, created_at FROM users ORDER BY created_at DESC",
            fetchall=True
        )
        return [cls.from_row(r) for r in rows] if rows else []

    def to_dict(self):
        return {
            'id': self.id,
            'username': self.username,
            'email': self.email,
            'full_name': self.full_name,
            'role': self.role,
            'is_active': self.is_active
        }
