-- ====================================================================
-- Initial Seed Data for Server Health Monitoring System
-- Default admin & technician passwords are generated during init_db.py
-- Default passwords:
--   Admin: admin / Admin@123
--   Technician: tech_alex / Tech@123
--   Technician: tech_sarah / Tech@123
-- ====================================================================

USE server_health_monitoring;

-- Default Global Thresholds (server_id is NULL for global defaults)
INSERT IGNORE INTO thresholds (server_id, metric_type, warning_value, critical_value, updated_by, updated_at)
VALUES
  (NULL, 'CPU', 70.0, 90.0, NULL, NOW()),
  (NULL, 'RAM', 75.0, 90.0, NULL, NOW()),
  (NULL, 'DISK', 80.0, 95.0, NULL, NOW());
