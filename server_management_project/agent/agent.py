#!/usr/bin/env python3
"""
PulseGuard Monitoring Agent
Lightweight, resilient metrics collection daemon for Linux Ubuntu servers.
Collects CPU, RAM, Disk, Uptime, and Hostname using psutil and sends via REST API.
"""

import os
import sys
import time
import json
import socket
import argparse
import logging
from datetime import datetime
import psutil
import requests

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s] [%(levelname)s] %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger("PulseGuardAgent")

def get_system_metrics():
    """
    Collects real-time hardware and OS metrics using psutil.
    """
    # 1. CPU Utilization (sampled over 1.0 second)
    cpu_percent = psutil.cpu_percent(interval=1.0)

    # 2. RAM Utilization
    mem = psutil.virtual_memory()
    ram_total_mb = round(mem.total / (1024 * 1024), 2)
    ram_used_mb = round(mem.used / (1024 * 1024), 2)
    ram_free_mb = round(mem.available / (1024 * 1024), 2)
    ram_percent = float(mem.percent)

    # 3. Disk Utilization (Root mount '/')
    # For cross-platform safety: '/' on Linux/Mac, or current drive root on Windows
    root_path = '/' if os.name != 'nt' else os.path.splitdrive(os.path.abspath('.'))[0] + '\\'
    disk = psutil.disk_usage(root_path)
    disk_total_gb = round(disk.total / (1024 * 1024 * 1024), 2)
    disk_used_gb = round(disk.used / (1024 * 1024 * 1024), 2)
    disk_free_gb = round(disk.free / (1024 * 1024 * 1024), 2)
    disk_percent = float(disk.percent)

    # 4. Hostname and Uptime
    hostname = socket.gethostname()
    uptime_seconds = int(time.time() - psutil.boot_time())

    return {
        'hostname': hostname,
        'cpu_percent': cpu_percent,
        'ram_percent': ram_percent,
        'ram_total_mb': ram_total_mb,
        'ram_used_mb': ram_used_mb,
        'ram_free_mb': ram_free_mb,
        'disk_percent': disk_percent,
        'disk_total_gb': disk_total_gb,
        'disk_used_gb': disk_used_gb,
        'disk_free_gb': disk_free_gb,
        'uptime_seconds': uptime_seconds,
        'timestamp': datetime.now().isoformat()
    }

def send_metrics(server_url, token, payload, timeout=10):
    """
    Sends metrics payload to backend REST API with authentication headers.
    """
    headers = {
        'Content-Type': 'application/json',
        'X-Server-Token': token,
        'User-Agent': 'PulseGuard-Agent/1.0'
    }
    response = requests.post(server_url, json=payload, headers=headers, timeout=timeout)
    return response

def load_config(config_file):
    """
    Loads agent configuration from a JSON file if present.
    """
    if os.path.exists(config_file):
        try:
            with open(config_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger.warning(f"Could not load config file {config_file}: {e}")
    return {}

def run_agent(server_url, token, interval=30, run_once=False):
    """
    Main loop for collecting and transmitting metrics periodically.
    """
    logger.info(f"PulseGuard Agent initialized.")
    logger.info(f"Target Server URL : {server_url}")
    logger.info(f"Collection Interval: {interval} seconds")
    logger.info(f"Token Verification : {token[:8]}...{token[-4:] if len(token) > 12 else ''}")

    consecutive_failures = 0

    while True:
        try:
            # 1. Collect system metrics
            metrics = get_system_metrics()
            logger.info(f"Collected Metrics -> CPU: {metrics['cpu_percent']}% | RAM: {metrics['ram_percent']}% ({metrics['ram_used_mb']}/{metrics['ram_total_mb']} MB) | Disk: {metrics['disk_percent']}%")

            # 2. Transmit to backend
            start_time = time.time()
            resp = send_metrics(server_url, token, metrics)
            latency = round((time.time() - start_time) * 1000, 1)

            if resp.status_code in (200, 201):
                logger.info(f"Metrics successfully transmitted in {latency}ms. Response: {resp.status_code}")
                consecutive_failures = 0
            elif resp.status_code == 401:
                logger.error(f"Authentication failed! HTTP 401: Invalid agent token. Check server configuration.")
            elif resp.status_code == 403:
                logger.warning(f"Server rejected metrics! HTTP 403: Server is deactivated or in maintenance mode.")
            else:
                logger.warning(f"Unexpected server response: HTTP {resp.status_code} - {resp.text}")

        except requests.exceptions.ConnectionError as ce:
            consecutive_failures += 1
            logger.warning(f"Connection failure to {server_url}. Backend may be temporarily unavailable. Retry in {interval}s. (Failure #{consecutive_failures})")
        except requests.exceptions.Timeout:
            consecutive_failures += 1
            logger.warning(f"Request timeout communicating with {server_url}. (Failure #{consecutive_failures})")
        except Exception as ex:
            consecutive_failures += 1
            logger.error(f"Unexpected error in metrics collection cycle: {ex}")

        if run_once:
            logger.info("One-shot run completed. Exiting.")
            break

        time.sleep(interval)

def main():
    parser = argparse.ArgumentParser(description="PulseGuard Linux Server Monitoring Agent")
    parser.add_argument('--server-url', help='PulseGuard backend metrics API URL (e.g. http://192.168.1.10:5000/api/v1/metrics)')
    parser.add_argument('--token', help='Unique Agent Token assigned by the Admin console')
    parser.add_argument('--interval', type=int, default=30, help='Metrics collection interval in seconds (default: 30)')
    parser.add_argument('--config', default='config.json', help='Path to configuration JSON file')
    parser.add_argument('--once', action='store_true', help='Collect and send metrics once, then exit (useful for testing)')
    parser.add_argument('--debug', action='store_true', help='Enable debug logging')

    args = parser.parse_args()

    if args.debug:
        logger.setLevel(logging.DEBUG)

    # Merge CLI arguments with config file
    config_path = os.path.join(os.path.dirname(__file__), args.config)
    file_config = load_config(config_path)

    server_url = args.server_url or file_config.get('server_url') or os.getenv('PULSEGUARD_SERVER_URL')
    token = args.token or file_config.get('token') or os.getenv('PULSEGUARD_TOKEN')
    interval = args.interval if args.interval != 30 else file_config.get('interval_seconds', 30)

    if not server_url:
        logger.error("Missing server URL! Provide via --server-url or config.json.")
        sys.exit(1)

    if not token:
        logger.error("Missing agent token! Provide via --token or config.json.")
        sys.exit(1)

    run_agent(server_url, token, interval=interval, run_once=args.once)

if __name__ == '__main__':
    main()
