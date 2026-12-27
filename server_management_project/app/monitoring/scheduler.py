import os
import logging
from apscheduler.schedulers.background import BackgroundScheduler
from app.monitoring.heartbeat import check_server_heartbeats

logger = logging.getLogger(__name__)

scheduler = None

def init_scheduler(app):
    """
    Initializes and starts APScheduler for background monitoring jobs.
    Avoids duplicate runs in Flask development auto-reloader using WERKZEUG_RUN_MAIN check.
    """
    global scheduler

    # When using Flask debug reloader, only run in the main child process
    if os.environ.get('WERKZEUG_RUN_MAIN') != 'true' and app.debug:
        logger.info("Skipping scheduler initialization in parent reloader process.")
        return

    if scheduler is None:
        scheduler = BackgroundScheduler(daemon=True)
        # Register heartbeat check every 30 seconds
        scheduler.add_job(
            func=check_server_heartbeats,
            trigger='interval',
            seconds=30,
            id='heartbeat_monitor_job',
            name='Check Server Heartbeat Timeouts',
            replace_existing=True
        )
        try:
            scheduler.start()
            logger.info("PulseGuard BackgroundScheduler started successfully (Heartbeat interval: 30s).")
        except Exception as e:
            logger.error(f"Failed to start BackgroundScheduler: {e}")

def shutdown_scheduler():
    global scheduler
    if scheduler and scheduler.running:
        scheduler.shutdown()
        logger.info("BackgroundScheduler shut down.")
