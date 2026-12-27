import os
import sys
import secrets
from datetime import datetime

# Add project root to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import mysql.connector
from werkzeug.security import generate_password_hash
from config import Config

def init_database():
    print(f"Connecting to MySQL server at {Config.DB_HOST}:{Config.DB_PORT} as {Config.DB_USER}...")
    
    # 1. Connect without database to ensure database exists
    conn = mysql.connector.connect(
        host=Config.DB_HOST,
        port=Config.DB_PORT,
        user=Config.DB_USER,
        password=Config.DB_PASSWORD,
        charset=Config.DB_CHARSET,
        collation="utf8_general_ci"
    )
    cursor = conn.cursor()
    cursor.execute(f"CREATE DATABASE IF NOT EXISTS {Config.DB_NAME} DEFAULT CHARACTER SET utf8 COLLATE utf8_general_ci;")
    cursor.close()
    conn.close()
    print(f"Database '{Config.DB_NAME}' verified/created.")

    # 2. Connect to the specific database
    conn = mysql.connector.connect(
        host=Config.DB_HOST,
        port=Config.DB_PORT,
        user=Config.DB_USER,
        password=Config.DB_PASSWORD,
        database=Config.DB_NAME,
        charset=Config.DB_CHARSET,
        collation="utf8_general_ci"
    )
    cursor = conn.cursor(dictionary=True)

    # 3. Read and execute schema.sql
    schema_path = os.path.join(os.path.dirname(__file__), 'schema.sql')
    print(f"Executing schema from {schema_path}...")
    with open(schema_path, 'r', encoding='utf-8') as f:
        schema_sql = f.read()

    # Split by statements
    statements = [stmt.strip() for stmt in schema_sql.split(';') if stmt.strip()]
    for stmt in statements:
        if stmt.startswith('--') or stmt.startswith('/*'):
            # clean comment-only lines
            lines = [l for l in stmt.splitlines() if not l.strip().startswith('--')]
            stmt = '\n'.join(lines).strip()
            if not stmt:
                continue
        try:
            cursor.execute(stmt)
        except mysql.connector.Error as err:
            # Skip database switch or informational notices
            if "USE " not in stmt:
                print(f"Note on query [{stmt[:40]}...]: {err}")
    conn.commit()
    print("Schema applied successfully.")

    # 4. Seed Default Users with hashed passwords
    now_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    users_to_seed = [
        ('admin', 'admin@example.com', 'Admin@123', 'System Administrator', 'ADMIN'),
        ('tech_alex', 'alex@example.com', 'Tech@123', 'Alex Morgan (Senior Tech)', 'TECHNICIAN'),
        ('tech_sarah', 'sarah@example.com', 'Tech@123', 'Sarah Jenkins (Infrastructure Tech)', 'TECHNICIAN')
    ]

    for uname, email, pwd, fname, role in users_to_seed:
        cursor.execute("SELECT id FROM users WHERE username = %s OR email = %s", (uname, email))
        row = cursor.fetchone()
        if not row:
            hashed = generate_password_hash(pwd)
            cursor.execute("""
                INSERT INTO users (username, email, password_hash, full_name, role, is_active, created_at, updated_at)
                VALUES (%s, %s, %s, %s, %s, 1, %s, %s)
            """, (uname, email, hashed, fname, role, now_str, now_str))
            print(f"Created initial user: {uname} ({role})")
        else:
            print(f"User '{uname}' already exists.")
    conn.commit()

    # 5. Seed Global Default Thresholds
    cursor.execute("SELECT id FROM thresholds WHERE server_id IS NULL AND metric_type = 'CPU'")
    if not cursor.fetchone():
        cursor.execute("""
            INSERT INTO thresholds (server_id, metric_type, warning_value, critical_value, updated_by, updated_at)
            VALUES 
                (NULL, 'CPU', 70.0, 90.0, NULL, %s),
                (NULL, 'RAM', 75.0, 90.0, NULL, %s),
                (NULL, 'DISK', 80.0, 95.0, NULL, %s)
        """, (now_str, now_str, now_str))
        conn.commit()
        print("Inserted default global thresholds (CPU: 70/90, RAM: 75/90, DISK: 80/95).")

    # 6. Seed Sample Initial Servers for testing
    sample_servers = [
        ('prod-web-01', '192.168.1.101', 'Linux Ubuntu 22.04 LTS', 'Production', 'Primary Public Web Application Server', 'Active', 'Healthy'),
        ('prod-db-01', '192.168.1.102', 'Linux Ubuntu 22.04 LTS', 'Production', 'Primary Database Cluster Node', 'Active', 'Healthy'),
        ('staging-app-01', '192.168.2.50', 'Linux Ubuntu 20.04 LTS', 'Testing', 'Staging Application Server for QA', 'Active', 'Healthy'),
        ('dev-worker-01', '192.168.3.10', 'Linux Ubuntu 22.04 LTS', 'Development', 'Background worker node for development', 'Active', 'Offline')
    ]

    for sname, ip, os_name, env, desc, m_stat, h_stat in sample_servers:
        cursor.execute("SELECT id FROM servers WHERE server_name = %s", (sname,))
        if not cursor.fetchone():
            token = secrets.token_hex(32)
            cursor.execute("""
                INSERT INTO servers (server_name, ip_address, os, environment, description, agent_token,
                                    monitoring_status, health_status, last_heartbeat, is_active, created_by, created_at, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 1, 1, %s, %s)
            """, (sname, ip, os_name, env, desc, token, m_stat, h_stat,
                  now_str if h_stat != 'Offline' else None, now_str, now_str))
            print(f"Created sample server: {sname} ({ip}) with token: {token[:12]}...")
    conn.commit()

    cursor.close()
    conn.close()
    print("Database initialization complete.")

if __name__ == '__main__':
    init_database()
