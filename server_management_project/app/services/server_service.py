import re
from app.models.server import Server
from app.models.activity_log import ActivityLog

class ServerService:
    IP_REGEX = r'^(?:(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)\.){3}(?:25[0-5]|2[0-4][0-9]|[01]?[0-9][0-9]?)$'

    @classmethod
    def validate_server_data(cls, server_name, ip_address, environment, monitoring_status='Active'):
        errors = []
        if not server_name or len(server_name.strip()) < 2:
            errors.append("Server name must be at least 2 characters long.")
        if not ip_address or not re.match(cls.IP_REGEX, ip_address.strip()):
            errors.append("A valid IPv4 address is required (e.g. 192.168.1.100).")
        if environment not in ['Development', 'Testing', 'Production']:
            errors.append("Environment must be Development, Testing, or Production.")
        if monitoring_status not in ['Active', 'Inactive', 'Maintenance']:
            errors.append("Monitoring status must be Active, Inactive, or Maintenance.")
        return errors

    @classmethod
    def register_server(cls, server_name, ip_address, os_name, environment, description, user_id, ip=None):
        errors = cls.validate_server_data(server_name, ip_address, environment)
        if errors:
            return None, errors

        server = Server.create(
            server_name=server_name.strip(),
            ip_address=ip_address.strip(),
            os_name=os_name.strip() if os_name else 'Linux Ubuntu',
            environment=environment,
            description=description.strip() if description else '',
            created_by=user_id,
            monitoring_status='Active'
        )

        ActivityLog.log(
            user_id=user_id,
            action='SERVER_REGISTERED',
            details=f"Registered server '{server.server_name}' ({server.ip_address}) in {server.environment}.",
            ip_address=ip
        )
        return server, None

    @classmethod
    def update_server(cls, server_id, server_name, ip_address, os_name, environment, description, monitoring_status, user_id, ip=None):
        errors = cls.validate_server_data(server_name, ip_address, environment, monitoring_status)
        if errors:
            return None, errors

        server = Server.get_by_id(server_id)
        if not server:
            return None, ["Server not found."]

        updated_server = Server.update(
            server_id=server_id,
            server_name=server_name.strip(),
            ip_address=ip_address.strip(),
            os_name=os_name.strip() if os_name else 'Linux Ubuntu',
            environment=environment,
            description=description.strip() if description else '',
            monitoring_status=monitoring_status
        )

        ActivityLog.log(
            user_id=user_id,
            action='SERVER_UPDATED',
            details=f"Updated server '{updated_server.server_name}' [ID: {server_id}]. Status: {monitoring_status}.",
            ip_address=ip
        )
        return updated_server, None

    @classmethod
    def toggle_active(cls, server_id, is_active, user_id, ip=None):
        server = Server.get_by_id(server_id)
        if not server:
            return None, "Server not found."

        updated = Server.toggle_active(server_id, is_active)
        state_str = "activated" if is_active else "deactivated"
        ActivityLog.log(
            user_id=user_id,
            action=f"SERVER_{'ACTIVATED' if is_active else 'DEACTIVATED'}",
            details=f"Server '{server.server_name}' was {state_str}.",
            ip_address=ip
        )
        return updated, None

    @classmethod
    def regenerate_token(cls, server_id, user_id, ip=None):
        server = Server.get_by_id(server_id)
        if not server:
            return None, "Server not found."

        new_token = Server.regenerate_token(server_id)
        ActivityLog.log(
            user_id=user_id,
            action='TOKEN_REGENERATED',
            details=f"Monitoring agent token regenerated for server '{server.server_name}' [ID: {server_id}].",
            ip_address=ip
        )
        return new_token, None

    @classmethod
    def delete_server(cls, server_id, user_id, ip=None):
        server = Server.get_by_id(server_id)
        if not server:
            return False, "Server not found."

        server_name = server.server_name
        Server.delete(server_id)
        ActivityLog.log(
            user_id=user_id,
            action='SERVER_DELETED',
            details=f"Server '{server_name}' [ID: {server_id}] and all associated metrics were deleted.",
            ip_address=ip
        )
        return True, None
