-- ====================================================================
-- Database Schema for Server Health Monitoring and Alert Management System
-- Database: server_health_monitoring
-- ====================================================================

CREATE DATABASE IF NOT EXISTS server_health_monitoring
  DEFAULT CHARACTER SET utf8
  DEFAULT COLLATE utf8_general_ci;

USE server_health_monitoring;

-- 1. Users Table (Administrators and Technicians)
CREATE TABLE IF NOT EXISTS users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(50) NOT NULL UNIQUE,
    email VARCHAR(100) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    full_name VARCHAR(100) NOT NULL,
    role ENUM('ADMIN', 'TECHNICIAN') NOT NULL DEFAULT 'TECHNICIAN',
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    INDEX idx_user_role (role),
    INDEX idx_user_active (is_active)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

-- 2. Servers Table
CREATE TABLE IF NOT EXISTS servers (
    id INT AUTO_INCREMENT PRIMARY KEY,
    server_name VARCHAR(100) NOT NULL,
    ip_address VARCHAR(45) NOT NULL,
    os VARCHAR(100) NOT NULL DEFAULT 'Linux Ubuntu',
    environment ENUM('Development', 'Testing', 'Production') NOT NULL DEFAULT 'Production',
    description TEXT,
    agent_token VARCHAR(64) NOT NULL UNIQUE,
    monitoring_status ENUM('Active', 'Inactive', 'Maintenance') NOT NULL DEFAULT 'Active',
    health_status ENUM('Healthy', 'Warning', 'Critical', 'Offline') NOT NULL DEFAULT 'Offline',
    last_heartbeat DATETIME NULL,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_by INT NULL,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL,
    INDEX idx_server_env (environment),
    INDEX idx_server_status (monitoring_status),
    INDEX idx_server_health (health_status),
    INDEX idx_server_token (agent_token)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

-- 3. Server Metrics Table (Timeseries collection)
CREATE TABLE IF NOT EXISTS server_metrics (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    server_id INT NOT NULL,
    cpu_percent FLOAT NOT NULL,
    ram_percent FLOAT NOT NULL,
    ram_total_mb FLOAT NOT NULL,
    ram_used_mb FLOAT NOT NULL,
    ram_free_mb FLOAT NOT NULL,
    disk_percent FLOAT NOT NULL,
    disk_total_gb FLOAT NOT NULL,
    disk_used_gb FLOAT NOT NULL,
    disk_free_gb FLOAT NOT NULL,
    uptime_seconds BIGINT NOT NULL,
    recorded_at DATETIME NOT NULL,
    FOREIGN KEY (server_id) REFERENCES servers(id) ON DELETE CASCADE,
    INDEX idx_metrics_server_time (server_id, recorded_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

-- 4. Thresholds Table
CREATE TABLE IF NOT EXISTS thresholds (
    id INT AUTO_INCREMENT PRIMARY KEY,
    server_id INT NULL,
    metric_type ENUM('CPU', 'RAM', 'DISK') NOT NULL,
    warning_value FLOAT NOT NULL,
    critical_value FLOAT NOT NULL,
    updated_by INT NULL,
    updated_at DATETIME NOT NULL,
    FOREIGN KEY (server_id) REFERENCES servers(id) ON DELETE CASCADE,
    FOREIGN KEY (updated_by) REFERENCES users(id) ON DELETE SET NULL,
    UNIQUE KEY uq_server_metric (server_id, metric_type),
    INDEX idx_thresh_server (server_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

-- 5. Alerts Table
CREATE TABLE IF NOT EXISTS alerts (
    id INT AUTO_INCREMENT PRIMARY KEY,
    server_id INT NOT NULL,
    metric_type ENUM('CPU', 'RAM', 'DISK', 'AVAILABILITY') NOT NULL,
    current_value FLOAT NULL,
    threshold_value FLOAT NULL,
    severity ENUM('Warning', 'Critical') NOT NULL,
    status ENUM('Active', 'Acknowledged', 'Resolved') NOT NULL DEFAULT 'Active',
    description TEXT NOT NULL,
    created_at DATETIME NOT NULL,
    resolved_at DATETIME NULL,
    FOREIGN KEY (server_id) REFERENCES servers(id) ON DELETE CASCADE,
    INDEX idx_alert_server (server_id),
    INDEX idx_alert_status (status),
    INDEX idx_alert_severity (severity),
    INDEX idx_alert_dedup (server_id, metric_type, status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

-- 6. Incidents Table
CREATE TABLE IF NOT EXISTS incidents (
    id INT AUTO_INCREMENT PRIMARY KEY,
    incident_number VARCHAR(20) NOT NULL UNIQUE,
    alert_id INT NULL,
    server_id INT NOT NULL,
    category VARCHAR(50) NOT NULL DEFAULT 'Server Infrastructure',
    short_description VARCHAR(255) NOT NULL,
    detailed_description TEXT NOT NULL,
    priority ENUM('Critical', 'High', 'Medium', 'Low') NOT NULL DEFAULT 'Medium',
    assigned_to INT NULL,
    status ENUM('New', 'Assigned', 'In Progress', 'On Hold', 'Resolved', 'Closed') NOT NULL DEFAULT 'New',
    external_reference_id VARCHAR(100) NULL,
    resolution_notes TEXT NULL,
    created_at DATETIME NOT NULL,
    resolved_at DATETIME NULL,
    updated_at DATETIME NOT NULL,
    FOREIGN KEY (alert_id) REFERENCES alerts(id) ON DELETE SET NULL,
    FOREIGN KEY (server_id) REFERENCES servers(id) ON DELETE CASCADE,
    FOREIGN KEY (assigned_to) REFERENCES users(id) ON DELETE SET NULL,
    INDEX idx_inc_server (server_id),
    INDEX idx_inc_assigned (assigned_to),
    INDEX idx_inc_status (status),
    INDEX idx_inc_priority (priority)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

-- 7. Incident Notes Table (Investigation and activity tracking)
CREATE TABLE IF NOT EXISTS incident_notes (
    id INT AUTO_INCREMENT PRIMARY KEY,
    incident_id INT NOT NULL,
    user_id INT NOT NULL,
    note TEXT NOT NULL,
    note_type ENUM('Work Note', 'Status Change', 'Resolution') NOT NULL DEFAULT 'Work Note',
    created_at DATETIME NOT NULL,
    FOREIGN KEY (incident_id) REFERENCES incidents(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    INDEX idx_note_incident (incident_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;

-- 8. Activity Logs Table (Audit logging)
CREATE TABLE IF NOT EXISTS activity_logs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NULL,
    action VARCHAR(100) NOT NULL,
    details TEXT NULL,
    ip_address VARCHAR(45) NULL,
    created_at DATETIME NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL,
    INDEX idx_act_user (user_id),
    INDEX idx_act_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8;
