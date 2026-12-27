from flask import Blueprint, render_template, request, session
from app.utils.decorators import admin_required
from app.models.user import User
from database.connection import execute_query

technicians_bp = Blueprint('technicians', __name__, url_prefix='/technicians')

@technicians_bp.route('')
@admin_required
def index():
    # Fetch technicians with their open, active, and resolved ticket counts
    query = """
        SELECT u.id, u.username, u.full_name, u.email, u.is_active, u.created_at,
               SUM(CASE WHEN i.status IN ('New', 'Assigned') THEN 1 ELSE 0 END) AS assigned_count,
               SUM(CASE WHEN i.status = 'In Progress' THEN 1 ELSE 0 END) AS in_progress_count,
               SUM(CASE WHEN i.status IN ('Resolved', 'Closed') THEN 1 ELSE 0 END) AS resolved_count,
               COUNT(i.id) AS total_assigned
        FROM users u
        LEFT JOIN incidents i ON u.id = i.assigned_to
        WHERE u.role = 'TECHNICIAN'
        GROUP BY u.id
        ORDER BY u.full_name ASC
    """
    technicians = execute_query(query, fetchall=True) or []

    return render_template('technicians/list.html', technicians=technicians)
