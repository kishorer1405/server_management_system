import logging
from datetime import datetime
from app.models.alert import Alert
from app.models.server import Server
from app.models.threshold import Threshold
from app.models.activity_log import ActivityLog
from database.connection import execute_query

logger = logging.getLogger(__name__)

class AlertService:
    @classmethod
    def evaluate_metrics(cls, server, cpu_percent, ram_percent, disk_percent):
        """
        Evaluates incoming psutil metrics against configured thresholds.
        Implements alert deduplication, severity escalation, and automatic recovery.
        """
        if not server or not server.is_active or server.monitoring_status == 'Inactive':
            return []

        # If server is in Maintenance mode, suppress alert creation
        is_maintenance = (server.monitoring_status == 'Maintenance')

        effective_thresholds = Threshold.get_effective_thresholds(server.id)
        metric_eval_list = [
            ('CPU', float(cpu_percent), effective_thresholds.get('CPU', {'warning': 70.0, 'critical': 90.0})),
            ('RAM', float(ram_percent), effective_thresholds.get('RAM', {'warning': 75.0, 'critical': 90.0})),
            ('DISK', float(disk_percent), effective_thresholds.get('DISK', {'warning': 80.0, 'critical': 95.0}))
        ]

        generated_alerts = []

        for metric_type, val, thresh in metric_eval_list:
            warn_thresh = float(thresh['warning'])
            crit_thresh = float(thresh['critical'])
            active_alert = Alert.get_active_alert(server.id, metric_type)

            if val >= crit_thresh:
                # Critical condition
                desc = f"{metric_type} utilization of {val:.1f}% exceeded Critical threshold of {crit_thresh:.1f}% on server '{server.server_name}'."
                if not is_maintenance:
                    from app.services.incident_service import IncidentService
                    if active_alert:
                        # Deduplication & Escalation: Update existing alert
                        updated = Alert.update_active_alert(
                            alert_id=active_alert.id,
                            current_value=val,
                            threshold_value=crit_thresh,
                            severity='Critical',
                            description=desc
                        )
                        generated_alerts.append(updated)
                        IncidentService.convert_alert_to_incident(updated, server)
                    else:
                        # Create new Critical Alert
                        new_alert = Alert.create(
                            server_id=server.id,
                            metric_type=metric_type,
                            current_value=val,
                            threshold_value=crit_thresh,
                            severity='Critical',
                            description=desc
                        )
                        generated_alerts.append(new_alert)
                        IncidentService.convert_alert_to_incident(new_alert, server)

            elif val >= warn_thresh:
                # Warning condition
                desc = f"{metric_type} utilization of {val:.1f}% exceeded Warning threshold of {warn_thresh:.1f}% on server '{server.server_name}'."
                if not is_maintenance:
                    if active_alert:
                        if active_alert.severity == 'Warning':
                            # Deduplicate: update latest value
                            updated = Alert.update_active_alert(
                                alert_id=active_alert.id,
                                current_value=val,
                                threshold_value=warn_thresh,
                                severity='Warning',
                                description=desc
                            )
                            generated_alerts.append(updated)
                        # If existing alert was Critical and value dropped to Warning, leave open until fully recovered
                    else:
                        # Create new Warning Alert
                        new_alert = Alert.create(
                            server_id=server.id,
                            metric_type=metric_type,
                            current_value=val,
                            threshold_value=warn_thresh,
                            severity='Warning',
                            description=desc
                        )
                        generated_alerts.append(new_alert)

            else:
                # Normal condition (val < warn_thresh) -> RECOVERY EVENT
                if active_alert:
                    logger.info(f"Recovery event for {metric_type} on server '{server.server_name}': Value {val:.1f}% normalized below threshold.")
                    Alert.resolve_active_alerts_for_metric(server.id, metric_type)

        # If server was previously marked Offline and is now submitting metrics, auto-resolve any AVAILABILITY alert!
        Alert.resolve_active_alerts_for_metric(server.id, 'AVAILABILITY')

        # Compute and update overall server health_status
        cls.recalculate_server_health(server.id)

        return generated_alerts

    @classmethod
    def recalculate_server_health(cls, server_id):
        """
        Updates the health_status column in servers table based on current active alerts.
        """
        counts = execute_query("""
            SELECT 
                SUM(CASE WHEN severity = 'Critical' THEN 1 ELSE 0 END) AS crit_count,
                SUM(CASE WHEN severity = 'Warning' THEN 1 ELSE 0 END) AS warn_count
            FROM alerts
            WHERE server_id = %s AND status IN ('Active', 'Acknowledged')
        """, (server_id,), fetchone=True) or {}

        crit_count = counts.get('crit_count') or 0
        warn_count = counts.get('warn_count') or 0

        if crit_count > 0:
            new_health = 'Critical'
        elif warn_count > 0:
            new_health = 'Warning'
        else:
            new_health = 'Healthy'

        Server.update_heartbeat(server_id, health_status=new_health)
        return new_health

    @classmethod
    def create_offline_alert(cls, server):
        """
        Generates an AVAILABILITY Critical alert when a server heartbeat times out.
        Automatically converts to an incident for technician resolution.
        """
        active_alert = Alert.get_active_alert(server.id, 'AVAILABILITY')
        if not active_alert:
            desc = f"Server '{server.server_name}' ({server.ip_address}) heartbeat timed out. Server is unreachable or monitoring agent stopped."
            alert = Alert.create(
                server_id=server.id,
                metric_type='AVAILABILITY',
                current_value=None,
                threshold_value=None,
                severity='Critical',
                description=desc
            )
            Server.update_heartbeat(server.id, health_status='Offline')
            from app.services.incident_service import IncidentService
            IncidentService.convert_alert_to_incident(alert, server)
            return alert
        else:
            # Server is already marked offline, ensure health_status stays Offline
            Server.update_heartbeat(server.id, health_status='Offline')
            return active_alert

    @classmethod
    def resolve_offline_alert(cls, server):
        """
        Resolves any open AVAILABILITY alert when server heartbeat is healthy.
        """
        Alert.resolve_active_alerts_for_metric(server.id, 'AVAILABILITY')

    @classmethod
    def acknowledge_alert(cls, alert_id, user_id=None, ip=None):
        alert = Alert.acknowledge_alert(alert_id)
        if alert:
            ActivityLog.log(
                user_id=user_id,
                action='ALERT_ACKNOWLEDGED',
                details=f"Alert #{alert_id} ({alert.severity} {alert.metric_type} on '{alert.server_name}') acknowledged.",
                ip_address=ip
            )
        return alert

    @classmethod
    def resolve_alert(cls, alert_id, user_id=None, ip=None):
        alert = Alert.resolve_alert(alert_id)
        if alert:
            ActivityLog.log(
                user_id=user_id,
                action='ALERT_RESOLVED',
                details=f"Alert #{alert_id} ({alert.severity} {alert.metric_type} on '{alert.server_name}') manually resolved.",
                ip_address=ip
            )
            cls.recalculate_server_health(alert.server_id)
        return alert
