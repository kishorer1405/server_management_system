import logging
from datetime import datetime
from config import Config
from app.models.server import Server
from app.services.alert_service import AlertService

logger = logging.getLogger(__name__)

def check_server_heartbeats():
    """
    Scans all actively monitored servers. If a server's last heartbeat exceeds
    HEARTBEAT_TIMEOUT_SECONDS, transitions its status to 'Offline' and creates
    a Critical AVAILABILITY alert.
    """
    timeout_seconds = getattr(Config, 'HEARTBEAT_TIMEOUT_SECONDS', 90)
    servers = Server.get_all(include_inactive=False)
    now = datetime.now()

    offline_count = 0
    checked_count = 0

    for server in servers:
        if server.monitoring_status != 'Active':
            continue

        checked_count += 1
        is_timed_out = False

        if server.last_heartbeat is None:
            is_timed_out = True
            elapsed = None
        else:
            last_hb = server.last_heartbeat
            if isinstance(last_hb, str):
                try:
                    last_hb = datetime.strptime(last_hb, '%Y-%m-%d %H:%M:%S')
                except Exception:
                    last_hb = now

            elapsed = (now - last_hb).total_seconds()
            if elapsed > timeout_seconds:
                is_timed_out = True

        if is_timed_out:
            offline_count += 1
            elapsed_str = f"{elapsed:.0f}s" if elapsed is not None else "Never"
            logger.warning(f"Heartbeat timeout for server '{server.server_name}' [ID: {server.id}]. Elapsed: {elapsed_str} > Threshold: {timeout_seconds}s. Marking Offline.")
            AlertService.create_offline_alert(server)
        else:
            # Active heartbeat verified - if server had an open offline alert, resolve it
            AlertService.resolve_offline_alert(server)

    logger.debug(f"Heartbeat scan completed: {checked_count} servers checked, {offline_count} offline/timed out.")
    return {
        'checked': checked_count,
        'offline': offline_count
    }
