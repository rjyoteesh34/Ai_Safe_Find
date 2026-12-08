"""
User Authentication Module for SAFE FIND system.
Handles user registration, login, logout, and session management.
"""

from functools import wraps
from flask import Blueprint, request, jsonify, session, redirect, url_for, flash, render_template
from models.user import User

auth_bp = Blueprint('auth', __name__, url_prefix='/api/auth')


def login_required(f):
    """Decorator to require login for routes."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return jsonify({'error': 'Authentication required'}), 401
        return f(*args, **kwargs)
    return decorated_function


def admin_required(f):
    """Decorator to require admin role for routes."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return jsonify({'error': 'Authentication required'}), 401
        from models.user import User
        user = User.get_by_id(session['user_id'])
        if not user or user.get('role') != 'admin':
            return jsonify({'error': 'Admin access required'}), 403
        return f(*args, **kwargs)
    return decorated_function


# === API Routes ===

@auth_bp.route('/register', methods=['POST'])
def register():
    """Register a new user via API."""
    data = request.get_json()
    if not data:
        return jsonify({'error': 'Invalid request'}), 400

    username = data.get('username', '').strip()
    email = data.get('email', '').strip()
    password = data.get('password', '')
    role = 'user'

    if not username or not email or not password:
        return jsonify({'error': 'Username, email, and password are required'}), 400

    if len(password) < 8:
        return jsonify({'error': 'Password must be at least 8 characters'}), 400

    # Check if user exists
    if User.get_by_username(username):
        return jsonify({'error': 'Username already exists'}), 409

    if User.get_by_email(email):
        return jsonify({'error': 'Email already registered'}), 409

    try:
        user_id = User.create(username, email, password, role)
        session['user_id'] = user_id
        session['username'] = username
        session['role'] = role
        return jsonify({
            'message': 'Registration successful',
            'user': {'id': user_id, 'username': username, 'email': email, 'role': role}
        }), 201
    except Exception as e:
        return jsonify({'error': f'Registration failed: {str(e)}'}), 500


@auth_bp.route('/login', methods=['POST'])
def login():
    """User login via API."""
    data = request.get_json()
    if not data:
        return jsonify({'error': 'Invalid request'}), 400

    username = data.get('username', '').strip()
    password = data.get('password', '')

    if not username or not password:
        return jsonify({'error': 'Username and password are required'}), 400

    user = User.authenticate(username, password)
    if user:
        session['user_id'] = user['id']
        session['username'] = user['username']
        session['role'] = user.get('role', 'user')
        return jsonify({
            'message': 'Login successful',
            'user': {'id': user['id'], 'username': user['username'], 'email': user['email'], 'role': user.get('role', 'user')}
        })
    else:
        return jsonify({'error': 'Invalid username or password'}), 401


@auth_bp.route('/logout', methods=['POST'])
def logout():
    """User logout via API."""
    session.clear()
    return jsonify({'message': 'Logged out successfully'})


@auth_bp.route('/me', methods=['GET'])
@login_required
def me():
    """Get current user info via API."""
    user = User.get_by_id(session['user_id'])
    if user:
        return jsonify({
            'user': {'id': user['id'], 'username': user['username'], 'email': user['email'], 'role': user.get('role', 'user')}
        })
    return jsonify({'error': 'User not found'}), 404


@auth_bp.route('/change-password', methods=['POST'])
@login_required
def change_password():
    """Change user password via API."""
    data = request.get_json()
    if not data:
        return jsonify({'error': 'Invalid request'}), 400

    old_password = data.get('old_password', '')
    new_password = data.get('new_password', '')

    if not old_password or not new_password:
        return jsonify({'error': 'Old and new passwords are required'}), 400

    if len(new_password) < 8:
        return jsonify({'error': 'New password must be at least 8 characters'}), 400

    success = User.change_password(session['user_id'], old_password, new_password)
    if success:
        return jsonify({'message': 'Password changed successfully'})
    return jsonify({'error': 'Invalid old password'}), 400


@auth_bp.route('/users', methods=['GET'])
@admin_required
def list_users():
    """List all users (admin only) via API."""
    limit = request.args.get('limit', 50, type=int)
    offset = request.args.get('offset', 0, type=int)
    users = User.list_all(limit, offset)
    total = User.count()
    return jsonify({
        'users': [dict(u) for u in users],
        'total': total,
        'limit': limit,
        'offset': offset
    })


@auth_bp.route('/users/<int:user_id>', methods=['DELETE'])
@admin_required
def delete_user(user_id):
    """Delete a user (admin only) via API."""
    if user_id == session['user_id']:
        return jsonify({'error': 'Cannot delete yourself'}), 400

    success = User.delete(user_id)
    if success:
        return jsonify({'message': 'User deleted successfully'})
    return jsonify({'error': 'User not found'}), 404


# === HTML Routes ===

@auth_bp.route('/login', methods=['GET'])
def login_html():
    """Login page."""
    if 'user_id' in session:
        return redirect(url_for('dashboard_page'))
    return render_template('auth/login.html')


@auth_bp.route('/register', methods=['GET'])
def register_html():
    """Registration page."""
    if 'user_id' in session:
        return redirect(url_for('dashboard_page'))
    return render_template('auth/register.html')


@auth_bp.route('/logout', methods=['GET'])
@login_required
def logout_html():
    """Logout page."""
    session.clear()
    return redirect(url_for('index'))
