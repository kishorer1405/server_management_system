from app.models.threshold import Threshold
from app.models.activity_log import ActivityLog

class ThresholdService:
    @classmethod
    def validate_threshold_values(cls, warning_val, critical_val):
        try:
            w = float(warning_val)
            c = float(critical_val)
        except (ValueError, TypeError):
            return False, "Threshold values must be valid numbers."

        if w <= 0 or w >= 100:
            return False, "Warning threshold must be between 1 and 99%."
        if c <= 0 or c > 100:
            return False, "Critical threshold must be between 1 and 100%."
        if w >= c:
            return False, "Critical threshold must be strictly greater than Warning threshold."

        return True, None

    @classmethod
    def update_global_thresholds(cls, cpu_warn, cpu_crit, ram_warn, ram_crit, disk_warn, disk_crit, user_id=None, ip=None):
        pairs = [
            ('CPU', cpu_warn, cpu_crit),
            ('RAM', ram_warn, ram_crit),
            ('DISK', disk_warn, disk_crit)
        ]

        for mtype, w, c in pairs:
            valid, err = cls.validate_threshold_values(w, c)
            if not valid:
                return False, f"Invalid {mtype} thresholds: {err}"

        for mtype, w, c in pairs:
            Threshold.save_global_threshold(mtype, float(w), float(c), user_id)

        ActivityLog.log(
            user_id=user_id,
            action='GLOBAL_THRESHOLDS_UPDATED',
            details=f"Updated global thresholds -> CPU: {cpu_warn}/{cpu_crit}%, RAM: {ram_warn}/{ram_crit}%, DISK: {disk_warn}/{disk_crit}%.",
            ip_address=ip
        )
        return True, None

    @classmethod
    def set_server_threshold(cls, server_id, metric_type, warning_val, critical_val, user_id=None, ip=None):
        if metric_type not in ['CPU', 'RAM', 'DISK']:
            return False, "Invalid metric type. Must be CPU, RAM, or DISK."

        valid, err = cls.validate_threshold_values(warning_val, critical_val)
        if not valid:
            return False, err

        Threshold.save_server_threshold(server_id, metric_type, float(warning_val), float(critical_val), user_id)
        ActivityLog.log(
            user_id=user_id,
            action='SERVER_THRESHOLD_SET',
            details=f"Set custom {metric_type} threshold on server [ID: {server_id}]: {warning_val}/{critical_val}%.",
            ip_address=ip
        )
        return True, None

    @classmethod
    def remove_server_threshold(cls, server_id, metric_type, user_id=None, ip=None):
        Threshold.delete_server_threshold(server_id, metric_type)
        ActivityLog.log(
            user_id=user_id,
            action='SERVER_THRESHOLD_REMOVED',
            details=f"Removed custom {metric_type} threshold on server [ID: {server_id}]. Reset to global default.",
            ip_address=ip
        )
        return True, None
