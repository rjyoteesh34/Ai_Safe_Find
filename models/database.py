"""
Database module for SAFE FIND system.
Handles SQLite database initialization, schema creation, and common operations.
"""

import sqlite3
import os
import secrets
import hashlib
from datetime import datetime
from contextlib import contextmanager
from config import Config


def _open_db_connection():
    conn = sqlite3.connect(Config.DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def get_db_connection():
    """Provide a database connection and always close it after use."""
    conn = _open_db_connection()
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def db_transaction():
    """Context manager for database transactions."""
    conn = _open_db_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(allow_demo_admin=True):
    """Initialize the database with all required tables."""
    admin_setup_error = None
    with db_transaction() as conn:
        cursor = conn.cursor()

        # Users table with salt column for password hashing
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                salt TEXT DEFAULT '',
                role TEXT DEFAULT 'user',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_login TIMESTAMP
            )
        ''')

        # Add salt column if it doesn't exist (for migration)
        cursor.execute("PRAGMA table_info(users)")
        columns = [col[1] for col in cursor.fetchall()]
        if 'salt' not in columns:
            cursor.execute('ALTER TABLE users ADD COLUMN salt TEXT DEFAULT ""')

        # Missing persons table with status field
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS missing_persons (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                age INTEGER,
                gender TEXT,
                last_seen_location TEXT,
                last_seen_date DATE,
                last_seen_datetime TIMESTAMP,
                contact_info TEXT,
                description TEXT,
                photo_path TEXT,
                status TEXT DEFAULT 'active',
                registered_by INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (registered_by) REFERENCES users (id)
            )
        ''')

        # Add status column if it doesn't exist (for migration)
        cursor.execute("PRAGMA table_info(missing_persons)")
        columns = [col[1] for col in cursor.fetchall()]
        if 'status' not in columns:
            cursor.execute('ALTER TABLE missing_persons ADD COLUMN status TEXT DEFAULT "active"')

        # Facial embeddings table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS facial_embeddings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                missing_person_id INTEGER NOT NULL,
                embedding BLOB NOT NULL,
                image_path TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (missing_person_id) REFERENCES missing_persons (id) ON DELETE CASCADE
            )
        ''')

        # Detection records table with verified field
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS detection_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_type TEXT NOT NULL,
                source_path TEXT,
                detected_faces INTEGER DEFAULT 0,
                matched_person_id INTEGER,
                similarity_score REAL,
                confidence_score REAL,
                detection_data TEXT,
                verified INTEGER DEFAULT NULL,
                verified_by INTEGER,
                verified_at TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (matched_person_id) REFERENCES missing_persons (id),
                FOREIGN KEY (verified_by) REFERENCES users (id)
            )
        ''')

        # Alerts table with photo_path for alert context
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                detection_record_id INTEGER NOT NULL,
                missing_person_id INTEGER NOT NULL,
                alert_type TEXT DEFAULT 'match',
                status TEXT DEFAULT 'pending',
                message TEXT,
                detection_photo_path TEXT,
                acknowledged_by INTEGER,
                acknowledged_at TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (detection_record_id) REFERENCES detection_records (id),
                FOREIGN KEY (missing_person_id) REFERENCES missing_persons (id),
                FOREIGN KEY (acknowledged_by) REFERENCES users (id)
            )
        ''')

        # System settings table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS system_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                description TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # Create indexes for better query performance
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_missing_persons_name ON missing_persons(name)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_detection_records_created ON detection_records(created_at)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_alerts_status ON alerts(status)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_facial_embeddings_person ON facial_embeddings(missing_person_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_detection_records_verified ON detection_records(verified)')

        # Insert default settings
        default_settings = [
            ('recognition_threshold', str(Config.RECOGNITION_THRESHOLD), 'Cosine similarity threshold for face matching'),
            ('detection_confidence', str(Config.DETECTION_CONFIDENCE_THRESHOLD), 'YOLOv8 detection confidence threshold'),
            ('alert_cooldown', str(Config.ALERT_COOLDOWN_SECONDS), 'Cooldown period between alerts in seconds'),
        ]
        for key, value, desc in default_settings:
            cursor.execute('''
                INSERT OR IGNORE INTO system_settings (key, value, description)
                VALUES (?, ?, ?)
            ''', (key, value, desc))

        # Create a development admin, or bootstrap/rotate the production admin from environment.
        cursor.execute('SELECT username, password_hash, salt FROM users WHERE role = ?', ('admin',))
        admins = cursor.fetchall()
        if not admins:
            username = os.environ.get('ADMIN_USERNAME', 'admin' if allow_demo_admin else '').strip()
            email = os.environ.get('ADMIN_EMAIL', 'admin@safefind.local' if allow_demo_admin else '').strip()
            password = os.environ.get('ADMIN_INITIAL_PASSWORD', 'admin123' if allow_demo_admin else '')
            if not username or not email or not password:
                admin_setup_error = (
                    'A production database needs an initial admin. Set ADMIN_USERNAME, '
                    'ADMIN_EMAIL, and ADMIN_INITIAL_PASSWORD before starting the app.'
                )
            elif not allow_demo_admin and len(password) < 12:
                admin_setup_error = 'ADMIN_INITIAL_PASSWORD must be at least 12 characters in production.'
            else:
                salt = secrets.token_hex(16)
                password_hash = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 100000).hex()
                cursor.execute('''
                    INSERT INTO users (username, email, password_hash, salt, role, created_at)
                    VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ''', (username, email, password_hash, salt, 'admin'))
        elif not allow_demo_admin:
            for admin in admins:
                default_hash = hashlib.pbkdf2_hmac(
                    'sha256',
                    b'admin123',
                    (admin['salt'] or '').encode(),
                    100000,
                ).hex()
                if secrets.compare_digest(default_hash, admin['password_hash']):
                    replacement_password = os.environ.get('ADMIN_INITIAL_PASSWORD', '')
                    if len(replacement_password) < 12:
                        admin_setup_error = (
                            'The production database still uses the demo admin password. '
                            'Set ADMIN_INITIAL_PASSWORD to a value of at least 12 characters to rotate it.'
                        )
                        break
                    replacement_salt = secrets.token_hex(16)
                    replacement_hash = hashlib.pbkdf2_hmac(
                        'sha256',
                        replacement_password.encode(),
                        replacement_salt.encode(),
                        100000,
                    ).hex()
                    cursor.execute(
                        'UPDATE users SET password_hash = ?, salt = ? WHERE username = ?',
                        (replacement_hash, replacement_salt, admin['username']),
                    )

    if admin_setup_error:
        raise RuntimeError(admin_setup_error)


def reset_db():
    """Reset the database (drop all tables)."""
    with db_transaction() as conn:
        cursor = conn.cursor()
        cursor.execute('DROP TABLE IF EXISTS alerts')
        cursor.execute('DROP TABLE IF EXISTS detection_records')
        cursor.execute('DROP TABLE IF EXISTS facial_embeddings')
        cursor.execute('DROP TABLE IF EXISTS missing_persons')
        cursor.execute('DROP TABLE IF EXISTS users')
        cursor.execute('DROP TABLE IF EXISTS system_settings')
    init_db()


def get_setting(key, default=None):
    """Get a system setting value."""
    with db_transaction() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT value FROM system_settings WHERE key = ?', (key,))
        row = cursor.fetchone()
        return row['value'] if row else default


def set_setting(key, value, description=None):
    """Set a system setting value."""
    with db_transaction() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            INSERT OR REPLACE INTO system_settings (key, value, description, updated_at)
            VALUES (?, ?, ?, CURRENT_TIMESTAMP)
        ''', (key, str(value), description))


if __name__ == '__main__':
    init_db()
    print("Database initialized successfully!")
