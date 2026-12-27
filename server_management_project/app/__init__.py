import os
import sys
from datetime import datetime
from flask import Flask, render_template, session

# Ensure root directory is on Python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from config import config_by_name
from app.services.auth_service import AuthService

def create_app(config_name=None):
    if config_name is None:
        config_name = os.getenv('FLASK_ENV', 'development')

    app = Flask(__name__)
    app.config.from_object(config_by_name.get(config_name, config_by_name['default']))

    # Register blueprints
    from app.routes.auth import auth_bp
    from app.routes.dashboard import dashboard_bp
    from app.routes.servers import servers_bp
    from app.routes.api import api_bp
    from app.routes.thresholds import thresholds_bp
    from app.routes.alerts import alerts_bp
    from app.routes.incidents import incidents_bp
    from app.routes.technicians import technicians_bp
    from app.routes.reports import reports_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(servers_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(thresholds_bp)
    app.register_blueprint(alerts_bp)
    app.register_blueprint(incidents_bp)
    app.register_blueprint(technicians_bp)
    app.register_blueprint(reports_bp)

    # Initialize BackgroundScheduler for monitoring heartbeat checks (skip in test mode)
    if not app.config.get('TESTING'):
        try:
            from app.monitoring.scheduler import init_scheduler
            init_scheduler(app)
        except Exception as e:
            app.logger.warning(f"Could not initialize scheduler: {e}")

    # Template context processor for global variables
    @app.context_processor
    def inject_globals():
        return {
            'current_user': AuthService.get_current_user(),
            'current_year': datetime.now().year,
            'app_title': 'PulseGuard ITSM - Server Health Monitoring'
        }

    # Template custom filters
    @app.template_filter('datetime_format')
    def datetime_format(value, format='%Y-%m-%d %H:%M:%S'):
        if value is None:
            return 'N/A'
        if isinstance(value, str):
            try:
                value = datetime.strptime(value, '%Y-%m-%d %H:%M:%S')
            except Exception:
                return value
        return value.strftime(format)

    @app.template_filter('time_ago')
    def time_ago(value):
        if not value:
            return 'Never'
        if isinstance(value, str):
            try:
                value = datetime.strptime(value, '%Y-%m-%d %H:%M:%S')
            except Exception:
                return value
        diff = datetime.now() - value
        seconds = int(diff.total_seconds())
        if seconds < 0:
            return 'Just now'
        if seconds < 60:
            return f"{seconds}s ago"
        minutes = seconds // 60
        if minutes < 60:
            return f"{minutes}m ago"
        hours = minutes // 60
        if hours < 24:
            return f"{hours}h ago"
        days = hours // 24
        return f"{days}d ago"

    # Custom Error handlers
    @app.errorhandler(403)
    def forbidden(e):
        return render_template('errors/403.html'), 403

    @app.errorhandler(404)
    def page_not_found(e):
        return render_template('errors/404.html'), 404

    @app.errorhandler(500)
    def internal_server_error(e):
        return render_template('errors/500.html'), 500

    return app
