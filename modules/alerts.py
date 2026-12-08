"""
Alert Generation Module for SAFE FIND system.
Generates and manages alerts for potential missing person matches.
"""

import json
from datetime import datetime, timedelta
from models.database import get_db_connection, db_transaction
from config import Config


def generate_alert(detection_record_id, missing_person_id, similarity_score, message=None, alert_type='match'):
    """
    Generate a new alert for a potential match.

    Args:
        detection_record_id: ID of the detection record
        missing_person_id: ID of the matched missing person
        similarity_score: Cosine similarity score
        message: Optional custom alert message
        alert_type: Type of alert ('match', 'high_confidence', 'review_needed')

    Returns:
        alert_id: ID of the created alert
    """
    if message is None:
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT name FROM missing_persons WHERE id = ?', (missing_person_id,))
            person = cursor.fetchone()
            person_name = person['name'] if person else 'Unknown'

        message = f"Potential match: {person_name} (similarity: {similarity_score:.2%})"

    # Check cooldown to avoid spam
    cooldown = Config.ALERT_COOLDOWN_SECONDS
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT created_at FROM alerts
            WHERE missing_person_id = ? AND status != 'false_positive'
            ORDER BY created_at DESC LIMIT 1
        ''', (missing_person_id,))
        last_alert = cursor.fetchone()

        if last_alert:
            last_time = datetime.fromisoformat(last_alert['created_at'])
            if datetime.now() - last_time < timedelta(seconds=cooldown):
                return None  # Skip alert due to cooldown

    with db_transaction() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO alerts
            (detection_record_id, missing_person_id, alert_type, status, message, created_at)
            VALUES (?, ?, ?, 'pending', ?, CURRENT_TIMESTAMP)
        ''', (detection_record_id, missing_person_id, alert_type, message))
        return cursor.lastrowid


def get_alerts(status=None, limit=50, offset=0, search=''):
    """
    Get alerts with optional status filter.

    Args:
        status: Filter by status ('pending', 'acknowledged', 'resolved', 'false_positive')
        limit: Maximum number of alerts to return
        offset: Pagination offset

    Returns:
        List of alerts with person and detection info
    """
    with get_db_connection() as conn:
        cursor = conn.cursor()

        where_clauses = []
        params = []
        if status:
            where_clauses.append('a.status = ?')
            params.append(status)

        if search:
            where_clauses.append("(COALESCE(mp.name, '') LIKE ? OR COALESCE(a.message, '') LIKE ?)")
            params.extend([f'%{search}%', f'%{search}%'])

        params.extend([limit, offset])
        where_clause = 'WHERE ' + ' AND '.join(where_clauses) if where_clauses else ''

        cursor.execute(f'''
            SELECT a.*, mp.name as person_name, mp.photo_path as person_photo,
                   dr.source_type, dr.similarity_score, dr.created_at as detection_time
            FROM alerts a
            JOIN missing_persons mp ON a.missing_person_id = mp.id
            JOIN detection_records dr ON a.detection_record_id = dr.id
            {where_clause}
            ORDER BY a.created_at DESC
            LIMIT ? OFFSET ?
        ''', params)
        alerts = cursor.fetchall()

    return [dict(a) for a in alerts]


def get_alert_by_id(alert_id):
    """Get a specific alert by ID."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT a.*, mp.name as person_name, mp.photo_path as person_photo,
                   mp.age, mp.gender, mp.last_seen_location, mp.contact_info,
                   dr.source_type, dr.similarity_score, dr.detection_data
            FROM alerts a
            JOIN missing_persons mp ON a.missing_person_id = mp.id
            JOIN detection_records dr ON a.detection_record_id = dr.id
            WHERE a.id = ?
        ''', (alert_id,))
        return cursor.fetchone()


def acknowledge_alert(alert_id, user_id):
    """Acknowledge an alert."""
    with db_transaction() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            UPDATE alerts
            SET status = 'acknowledged', acknowledged_by = ?, acknowledged_at = CURRENT_TIMESTAMP
            WHERE id = ? AND status = 'pending'
        ''', (user_id, alert_id))
        return cursor.rowcount > 0


def resolve_alert(alert_id, user_id, resolution='resolved'):
    """Resolve an alert (mark as resolved or false positive)."""
    if resolution not in ('resolved', 'false_positive'):
        resolution = 'resolved'

    with db_transaction() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            UPDATE alerts
            SET status = ?, acknowledged_by = ?, acknowledged_at = CURRENT_TIMESTAMP
            WHERE id = ?
        ''', (resolution, user_id, alert_id))
        return cursor.rowcount > 0


def get_alert_stats():
    """Get alert statistics for dashboard."""
    with get_db_connection() as conn:
        cursor = conn.cursor()

        # Total alerts by status
        cursor.execute('SELECT status, COUNT(*) as count FROM alerts GROUP BY status')
        status_counts = {row['status']: row['count'] for row in cursor.fetchall()}

        # Recent alerts (last 24 hours)
        cursor.execute('''
            SELECT COUNT(*) as count FROM alerts
            WHERE created_at >= datetime('now', '-1 day')
        ''')
        recent_count = cursor.fetchone()['count']

        # Top matched persons
        cursor.execute('''
            SELECT mp.name, COUNT(*) as match_count
            FROM alerts a
            JOIN missing_persons mp ON a.missing_person_id = mp.id
            WHERE a.status != 'false_positive'
            GROUP BY mp.id
            ORDER BY match_count DESC
            LIMIT 10
        ''')
        top_matches = cursor.fetchall()

    return {
        'status_counts': status_counts,
        'recent_24h': recent_count,
        'top_matches': [dict(m) for m in top_matches]
    }


def delete_old_alerts(days=30):
    """Delete alerts older than specified days (cleanup)."""
    with db_transaction() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            DELETE FROM alerts
            WHERE created_at < datetime('now', ?) AND status IN ('resolved', 'false_positive')
        ''', (f'-{days} days',))
        return cursor.rowcount


# Flask Blueprint for alert API
from flask import Blueprint, request, jsonify, session
from modules.auth import login_required

alerts_bp = Blueprint('alerts', __name__, url_prefix='/api/alerts')


@alerts_bp.route('/', methods=['GET'])
@login_required
def list_alerts():
    """List alerts with pagination and filters."""
    status = request.args.get('status', '').strip() or None
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', Config.ITEMS_PER_PAGE, type=int)
    offset = (page - 1) * per_page

    search = request.args.get('search', '').strip()
    alerts = get_alerts(status, per_page, offset, search)

    # Get total count
    with get_db_connection() as conn:
        cursor = conn.cursor()
        where_clauses = []
        params = []
        if status:
            where_clauses.append('a.status = ?')
            params.append(status)
        if search:
            where_clauses.append("(COALESCE(mp.name, '') LIKE ? OR COALESCE(a.message, '') LIKE ?)")
            params.extend([f'%{search}%', f'%{search}%'])
        where_sql = 'WHERE ' + ' AND '.join(where_clauses) if where_clauses else ''
        cursor.execute(f'''
            SELECT COUNT(*) as count
            FROM alerts a
            LEFT JOIN missing_persons mp ON mp.id = a.missing_person_id
            {where_sql}
        ''', params)
        total = cursor.fetchone()['count']

    return jsonify({
        'alerts': alerts,
        'total': total,
        'page': page,
        'per_page': per_page,
        'total_pages': (total + per_page - 1) // per_page
    })


@alerts_bp.route('/<int:alert_id>', methods=['GET'])
@login_required
def get_alert(alert_id):
    """Get a specific alert."""
    alert = get_alert_by_id(alert_id)
    if not alert:
        return jsonify({'error': 'Alert not found'}), 404
    return jsonify(dict(alert))


@alerts_bp.route('/<int:alert_id>/acknowledge', methods=['POST'])
@login_required
def acknowledge_alert_route(alert_id):
    """Acknowledge an alert."""
    success = acknowledge_alert(alert_id, session['user_id'])
    if success:
        return jsonify({'message': 'Alert acknowledged'})
    return jsonify({'error': 'Alert not found or already acknowledged'}), 404


@alerts_bp.route('/<int:alert_id>/resolve', methods=['POST'])
@login_required
def resolve_alert_route(alert_id):
    """Resolve an alert."""
    data = request.get_json() or {}
    resolution = data.get('resolution', 'resolved')

    success = resolve_alert(alert_id, session['user_id'], resolution)
    if success:
        return jsonify({'message': f'Alert marked as {resolution}'})
    return jsonify({'error': 'Alert not found'}), 404


@alerts_bp.route('/stats', methods=['GET'])
@login_required
def alert_stats():
    """Get alert statistics."""
    stats = get_alert_stats()
    return jsonify(stats)