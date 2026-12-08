"""
User authentication models for SAFE FIND system.
Handles user registration, login, password hashing, and session management.
"""

import hashlib
import hmac
import secrets
import uuid
from datetime import datetime
from models.database import get_db_connection, db_transaction


class User:
    """User model for authentication and authorization."""

    @staticmethod
    def hash_password(password: str, salt: str = None) -> tuple:
        """Hash a password with salt using PBKDF2."""
        if salt is None:
            salt = secrets.token_hex(16)
        hash_obj = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 100000)
        return hash_obj.hex(), salt

    @staticmethod
    def verify_password(password: str, password_hash: str, salt: str) -> bool:
        """Verify a password against stored hash."""
        hash_obj = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 100000)
        return hmac.compare_digest(hash_obj.hex(), password_hash)

    @classmethod
    def create(cls, username: str, email: str, password: str, role: str = 'user') -> int:
        """Create a new user."""
        password_hash, salt = cls.hash_password(password)
        with db_transaction() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO users (username, email, password_hash, salt, role, created_at)
                VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ''', (username, email, password_hash, salt, role))
            return cursor.lastrowid

    @classmethod
    def get_by_id(cls, user_id: int) -> dict:
        """Get user by ID."""
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM users WHERE id = ?', (user_id,))
            user = cursor.fetchone()
            return dict(user) if user else None

    @classmethod
    def get_by_username(cls, username: str) -> dict:
        """Get user by username."""
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM users WHERE username = ?', (username,))
            user = cursor.fetchone()
            return dict(user) if user else None

    @classmethod
    def get_by_email(cls, email: str) -> dict:
        """Get user by email."""
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM users WHERE email = ?', (email,))
            user = cursor.fetchone()
            return dict(user) if user else None

    @classmethod
    def authenticate(cls, username: str, password: str) -> dict:
        """Authenticate a user with username and password."""
        user = cls.get_by_username(username)
        if user:
            salt = user.get('salt') or ''
            if cls.verify_password(password, user['password_hash'], salt):
                # Update last login
                with db_transaction() as conn:
                    cursor = conn.cursor()
                    cursor.execute('UPDATE users SET last_login = CURRENT_TIMESTAMP WHERE id = ?', (user['id'],))
                return user
        return None

    @classmethod
    def update_last_login(cls, user_id: int):
        """Update user's last login timestamp."""
        with db_transaction() as conn:
            cursor = conn.cursor()
            cursor.execute('UPDATE users SET last_login = CURRENT_TIMESTAMP WHERE id = ?', (user_id,))

    @classmethod
    def change_password(cls, user_id: int, old_password: str, new_password: str) -> bool:
        """Change user's password."""
        user = cls.get_by_id(user_id)
        if user:
            salt = user.get('salt') or ''
            if cls.verify_password(old_password, user['password_hash'], salt):
                new_hash, new_salt = cls.hash_password(new_password)
                with db_transaction() as conn:
                    cursor = conn.cursor()
                    cursor.execute('UPDATE users SET password_hash = ?, salt = ? WHERE id = ?',
                                   (new_hash, new_salt, user_id))
                return True
        return False

    @classmethod
    def list_all(cls, limit: int = 50, offset: int = 0) -> list:
        """List all users with pagination."""
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT id, username, email, role, created_at, last_login FROM users LIMIT ? OFFSET ?',
                           (limit, offset))
            return cursor.fetchall()

    @classmethod
    def count(cls) -> int:
        """Count total users."""
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT COUNT(*) as count FROM users')
            return cursor.fetchone()['count']

    @classmethod
    def delete(cls, user_id: int) -> bool:
        """Delete a user."""
        with db_transaction() as conn:
            cursor = conn.cursor()
            cursor.execute('DELETE FROM users WHERE id = ?', (user_id,))
            return cursor.rowcount > 0

    @classmethod
    def is_admin(cls, user_id: int) -> bool:
        """Check if user has admin role."""
        user = cls.get_by_id(user_id)
        return user and user.get('role') == 'admin'


# For Flask-Login integration
from flask_login import UserMixin

class UserObject(UserMixin):
    """Flask-Login compatible user object."""

    def __init__(self, user_dict):
        self.id = user_dict['id']
        self.username = user_dict['username']
        self.email = user_dict['email']
        self.role = user_dict.get('role', 'user')
        self._is_authenticated = True
        self._is_active = True
        self._is_anonymous = False

    @property
    def is_authenticated(self):
        return self._is_authenticated

    @property
    def is_active(self):
        return self._is_active

    @property
    def is_anonymous(self):
        return self._is_anonymous

    def get_id(self):
        return str(self.id)

    def is_admin_user(self):
        return self.role == 'admin'
