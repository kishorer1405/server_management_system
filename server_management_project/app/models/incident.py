from datetime import datetime
from database.connection import execute_query

class Incident:
    def __init__(self, id, incident_number, alert_id, server_id, category,
                 short_description, detailed_description, priority='Medium',
                 assigned_to=None, status='New', external_reference_id=None,
                 resolution_notes=None, created_at=None, resolved_at=None,
                 updated_at=None, server_name=None, ip_address=None,
                 technician_name=None, technician_username=None):
        self.id = id
        self.incident_number = incident_number
        self.alert_id = alert_id
        self.server_id = server_id
        self.category = category
        self.short_description = short_description
        self.detailed_description = detailed_description
        self.priority = priority
        self.assigned_to = assigned_to
        self.status = status
        self.external_reference_id = external_reference_id
        self.resolution_notes = resolution_notes
        self.created_at = created_at
        self.resolved_at = resolved_at
        self.updated_at = updated_at
        self.server_name = server_name
        self.ip_address = ip_address
        self.technician_name = technician_name
        self.technician_username = technician_username

    @staticmethod
    def from_row(row):
        if not row:
            return None
        return Incident(
            id=row['id'],
            incident_number=row['incident_number'],
            alert_id=row.get('alert_id'),
            server_id=row['server_id'],
            category=row['category'],
            short_description=row['short_description'],
            detailed_description=row['detailed_description'],
            priority=row.get('priority', 'Medium'),
            assigned_to=row.get('assigned_to'),
            status=row.get('status', 'New'),
            external_reference_id=row.get('external_reference_id'),
            resolution_notes=row.get('resolution_notes'),
            created_at=row.get('created_at'),
            resolved_at=row.get('resolved_at'),
            updated_at=row.get('updated_at'),
            server_name=row.get('server_name'),
            ip_address=row.get('ip_address'),
            technician_name=row.get('technician_name'),
            technician_username=row.get('technician_username')
        )

    @classmethod
    def generate_incident_number(cls):
        """
        Generates standard ITSM incident number e.g. INC1001, INC1002...
        """
        row = execute_query("SELECT MAX(id) AS max_id FROM incidents", fetchone=True)
        max_id = (row.get('max_id') or 0) + 1
        return f"INC{1000 + max_id}"

    @classmethod
    def get_by_id(cls, incident_id):
        row = execute_query("""
            SELECT i.*, s.server_name, s.ip_address, u.full_name AS technician_name, u.username AS technician_username
            FROM incidents i
            JOIN servers s ON i.server_id = s.id
            LEFT JOIN users u ON i.assigned_to = u.id
            WHERE i.id = %s
        """, (incident_id,), fetchone=True)
        return cls.from_row(row)

    @classmethod
    def get_by_number(cls, inc_number):
        row = execute_query("""
            SELECT i.*, s.server_name, s.ip_address, u.full_name AS technician_name, u.username AS technician_username
            FROM incidents i
            JOIN servers s ON i.server_id = s.id
            LEFT JOIN users u ON i.assigned_to = u.id
            WHERE i.incident_number = %s
        """, (inc_number,), fetchone=True)
        return cls.from_row(row)

    @classmethod
    def get_active_for_alert(cls, alert_id):
        """
        Finds existing open incident for an alert (prevents duplicate incidents).
        """
        row = execute_query("""
            SELECT * FROM incidents
            WHERE alert_id = %s AND status NOT IN ('Resolved', 'Closed')
            LIMIT 1
        """, (alert_id,), fetchone=True)
        return cls.from_row(row)

    @classmethod
    def get_active_for_server_and_category(cls, server_id, category):
        """
        Finds open incident on the same server and category (deduplication safeguard).
        """
        row = execute_query("""
            SELECT * FROM incidents
            WHERE server_id = %s AND category = %s AND status NOT IN ('Resolved', 'Closed')
            LIMIT 1
        """, (server_id, category), fetchone=True)
        return cls.from_row(row)

    @classmethod
    def create(cls, server_id, alert_id, category, short_description, detailed_description, priority='High', assigned_to=None):
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        inc_number = cls.generate_incident_number()
        initial_status = 'Assigned' if assigned_to else 'New'

        inc_id = execute_query("""
            INSERT INTO incidents (
                incident_number, alert_id, server_id, category, short_description,
                detailed_description, priority, assigned_to, status, created_at, updated_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (
            inc_number, alert_id, server_id, category, short_description,
            detailed_description, priority, assigned_to, initial_status, now, now
        ), commit=True)

        return cls.get_by_id(inc_id)

    @classmethod
    def assign(cls, incident_id, technician_id):
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        execute_query("""
            UPDATE incidents
            SET assigned_to = %s,
                status = CASE WHEN status = 'New' THEN 'Assigned' ELSE status END,
                updated_at = %s
            WHERE id = %s
        """, (technician_id, now, incident_id), commit=True)
        return cls.get_by_id(incident_id)

    @classmethod
    def update_status(cls, incident_id, new_status):
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        execute_query("""
            UPDATE incidents
            SET status = %s, updated_at = %s
            WHERE id = %s
        """, (new_status, now, incident_id), commit=True)
        return cls.get_by_id(incident_id)

    @classmethod
    def resolve(cls, incident_id, resolution_notes):
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        execute_query("""
            UPDATE incidents
            SET status = 'Resolved', resolution_notes = %s, resolved_at = %s, updated_at = %s
            WHERE id = %s
        """, (resolution_notes, now, now, incident_id), commit=True)
        return cls.get_by_id(incident_id)

    @classmethod
    def get_all(cls, status=None, priority=None, assigned_to=None, server_id=None, limit=100):
        query = """
            SELECT i.*, s.server_name, s.ip_address, s.environment,
                   u.full_name AS technician_name, u.username AS technician_username
            FROM incidents i
            JOIN servers s ON i.server_id = s.id
            LEFT JOIN users u ON i.assigned_to = u.id
            WHERE 1=1
        """
        params = []
        if status and status != 'All':
            if status == 'Open':
                query += " AND i.status IN ('New', 'Assigned', 'In Progress', 'On Hold')"
            else:
                query += " AND i.status = %s"
                params.append(status)
        if priority and priority != 'All':
            query += " AND i.priority = %s"
            params.append(priority)
        if assigned_to and assigned_to != 'All':
            if assigned_to == 'Unassigned':
                query += " AND i.assigned_to IS NULL"
            else:
                query += " AND i.assigned_to = %s"
                params.append(assigned_to)
        if server_id and server_id != 'All':
            query += " AND i.server_id = %s"
            params.append(server_id)

        query += """
            ORDER BY 
                CASE i.priority 
                    WHEN 'Critical' THEN 1 
                    WHEN 'High' THEN 2 
                    WHEN 'Medium' THEN 3 
                    ELSE 4 
                END,
                i.created_at DESC
            LIMIT %s
        """
        params.append(limit)

        rows = execute_query(query, tuple(params), fetchall=True) or []
        return [cls.from_row(r) for r in rows]

    @classmethod
    def get_counts(cls, technician_id=None):
        where_clause = ""
        params = ()
        if technician_id:
            where_clause = "WHERE assigned_to = %s"
            params = (technician_id,)

        row = execute_query(f"""
            SELECT 
                SUM(CASE WHEN status IN ('New', 'Assigned', 'In Progress', 'On Hold') THEN 1 ELSE 0 END) AS open_incidents,
                SUM(CASE WHEN priority = 'Critical' AND status NOT IN ('Resolved', 'Closed') THEN 1 ELSE 0 END) AS critical_incidents,
                SUM(CASE WHEN status = 'In Progress' THEN 1 ELSE 0 END) AS in_progress_incidents,
                SUM(CASE WHEN status = 'Resolved' THEN 1 ELSE 0 END) AS resolved_incidents,
                COUNT(*) AS total_incidents
            FROM incidents
            {where_clause}
        """, params, fetchone=True) or {}

        return {
            'open_incidents': int(row.get('open_incidents') or 0),
            'critical_incidents': int(row.get('critical_incidents') or 0),
            'in_progress_incidents': int(row.get('in_progress_incidents') or 0),
            'resolved_incidents': int(row.get('resolved_incidents') or 0),
            'total_incidents': int(row.get('total_incidents') or 0)
        }


class IncidentNote:
    def __init__(self, id, incident_id, user_id, note, note_type='Work Note', created_at=None, user_full_name=None, user_role=None):
        self.id = id
        self.incident_id = incident_id
        self.user_id = user_id
        self.note = note
        self.note_type = note_type
        self.created_at = created_at
        self.user_full_name = user_full_name
        self.user_role = user_role

    @staticmethod
    def from_row(row):
        if not row:
            return None
        return IncidentNote(
            id=row['id'],
            incident_id=row['incident_id'],
            user_id=row['user_id'],
            note=row['note'],
            note_type=row.get('note_type', 'Work Note'),
            created_at=row.get('created_at'),
            user_full_name=row.get('user_full_name'),
            user_role=row.get('user_role')
        )

    @classmethod
    def create(cls, incident_id, user_id, note, note_type='Work Note'):
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        note_id = execute_query("""
            INSERT INTO incident_notes (incident_id, user_id, note, note_type, created_at)
            VALUES (%s, %s, %s, %s, %s)
        """, (incident_id, user_id, note, note_type, now), commit=True)
        return note_id

    @classmethod
    def get_for_incident(cls, incident_id):
        rows = execute_query("""
            SELECT n.*, u.full_name AS user_full_name, u.role AS user_role
            FROM incident_notes n
            JOIN users u ON n.user_id = u.id
            WHERE n.incident_id = %s
            ORDER BY n.created_at DESC
        """, (incident_id,), fetchall=True) or []
        return [cls.from_row(r) for r in rows]
