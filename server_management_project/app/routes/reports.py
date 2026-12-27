from datetime import datetime
from flask import Blueprint, render_template, request, Response, redirect, url_for
from app.utils.decorators import login_required
from app.models.server import Server
from app.services.report_service import ReportService

reports_bp = Blueprint('reports', __name__, url_prefix='/reports')

@reports_bp.route('')
@login_required
def index():
    report_type = request.args.get('type', 'performance')
    server_id = request.args.get('server_id', 'All')
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    severity = request.args.get('severity', 'All')
    status = request.args.get('status', 'All')

    servers = Server.get_all(include_inactive=True)

    if report_type == 'alerts':
        data = ReportService.get_alert_history_report(
            server_id=server_id, severity=severity, status=status,
            start_date=start_date, end_date=end_date
        )
    elif report_type == 'incidents':
        data = ReportService.get_incident_resolution_report(
            server_id=server_id, status=status,
            start_date=start_date, end_date=end_date
        )
    elif report_type == 'availability':
        data = ReportService.get_availability_report()
    else:
        # Default to performance
        report_type = 'performance'
        data = ReportService.get_performance_report(
            server_id=server_id, start_date=start_date, end_date=end_date
        )

    return render_template(
        'reports/index.html',
        report_type=report_type,
        data=data,
        servers=servers,
        selected_server=server_id,
        start_date=start_date or '',
        end_date=end_date or '',
        selected_severity=severity,
        selected_status=status
    )

@reports_bp.route('/export')
@login_required
def export_csv():
    report_type = request.args.get('type', 'performance')
    server_id = request.args.get('server_id', 'All')
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    severity = request.args.get('severity', 'All')
    status = request.args.get('status', 'All')

    if report_type == 'alerts':
        data = ReportService.get_alert_history_report(server_id=server_id, severity=severity, status=status, start_date=start_date, end_date=end_date, limit=5000)
    elif report_type == 'incidents':
        data = ReportService.get_incident_resolution_report(server_id=server_id, status=status, start_date=start_date, end_date=end_date, limit=5000)
    elif report_type == 'availability':
        data = ReportService.get_availability_report()
    else:
        report_type = 'performance'
        data = ReportService.get_performance_report(server_id=server_id, start_date=start_date, end_date=end_date, limit=5000)

    csv_data = ReportService.export_to_csv(report_type, data)
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = f"pulseguard_{report_type}_report_{timestamp}.csv"

    return Response(
        csv_data,
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )
