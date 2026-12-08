"""
Detection History Module for SAFE FIND system.
Stores and retrieves detection history and alert events.
"""

from datetime import datetime, timedelta
from flask import Blueprint, request, jsonify, session
from models.database import get_db_connection, db_transaction
from config import Config
from modules.auth import login_required

history_bp = Blueprint('history', __name__, url_prefix='/api/history')


@history_bp.route('/detections', methods=['GET'])
@login_required
def list_detections():
    """List detection records with pagination and filters."""
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', Config.ITEMS_PER_PAGE, type=int)
    source_type = request.args.get('source_type', '').strip() or None
    search = request.args.get('search', '').strip()
    verified = request.args.get('verified', '').strip()
    matched_only = request.args.get('matched_only', 'false').lower() == 'true'
    days = request.args.get('days', 0, type=int)

    offset = (page - 1) * per_page

    with get_db_connection() as conn:
        cursor = conn.cursor()

        where_clauses = []
        params = []

        if source_type:
            where_clauses.append('dr.source_type = ?')
            params.append(source_type)

        if search:
            where_clauses.append("(COALESCE(mp.name, '') LIKE ? OR COALESCE(dr.source_path, '') LIKE ?)")
            params.extend([f'%{search}%', f'%{search}%'])

        if verified == 'verified':
            where_clauses.append('dr.verified = 1')
        elif verified == 'not-verified':
            where_clauses.append('dr.verified = 0')
        elif verified == 'pending':
            where_clauses.append('dr.verified IS NULL')

        if matched_only:
            where_clauses.append('dr.matched_person_id IS NOT NULL')

        if days > 0:
            where_clauses.append("created_at >= datetime('now', ?)")
            params.append(f'-{days} days')

        where_sql = 'WHERE ' + ' AND '.join(where_clauses) if where_clauses else ''

        # Get total count
        cursor.execute(f'''
            SELECT COUNT(*) as count
            FROM detection_records dr
            LEFT JOIN missing_persons mp ON mp.id = dr.matched_person_id
            {where_sql}
        ''', params)
        total = cursor.fetchone()['count']

        # Get paginated results
        params.extend([per_page, offset])
        cursor.execute(f'''
            SELECT dr.*, mp.name as matched_person_name
            FROM detection_records dr
            LEFT JOIN missing_persons mp ON dr.matched_person_id = mp.id
            {where_sql}
            ORDER BY dr.created_at DESC
            LIMIT ? OFFSET ?
        ''', params)
        detections = cursor.fetchall()

    return jsonify({
        'detections': [dict(d) for d in detections],
        'total': total,
        'page': page,
        'per_page': per_page,
        'total_pages': (total + per_page - 1) // per_page
    })


@history_bp.route('/detections/<int:detection_id>', methods=['GET'])
@login_required
def get_detection(detection_id):
    """Get a specific detection record."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT dr.*, mp.name as matched_person_name, mp.photo_path as matched_person_photo
            FROM detection_records dr
            LEFT JOIN missing_persons mp ON dr.matched_person_id = mp.id
            WHERE dr.id = ?
        ''', (detection_id,))
        detection = cursor.fetchone()

    if not detection:
        return jsonify({'error': 'Detection not found'}), 404

    return jsonify(dict(detection))


@history_bp.route('/detections/stats', methods=['GET'])
@login_required
def detection_stats():
    """Get detection statistics for dashboard."""
    days = request.args.get('days', 30, type=int)

    with get_db_connection() as conn:
        cursor = conn.cursor()

        # Total detections
        cursor.execute(f'''
            SELECT COUNT(*) as count FROM detection_records
            WHERE created_at >= datetime('now', ?)
        ''', (f'-{days} days',))
        total = cursor.fetchone()['count']

        # Detections by source type
        cursor.execute(f'''
            SELECT source_type, COUNT(*) as count
            FROM detection_records
            WHERE created_at >= datetime('now', ?)
            GROUP BY source_type
        ''', (f'-{days} days',))
        by_source = {row['source_type']: row['count'] for row in cursor.fetchall()}

        # Matched vs unmatched
        cursor.execute(f'''
            SELECT
                SUM(CASE WHEN matched_person_id IS NOT NULL THEN 1 ELSE 0 END) as matched,
                SUM(CASE WHEN matched_person_id IS NULL THEN 1 ELSE 0 END) as unmatched
            FROM detection_records
            WHERE created_at >= datetime('now', ?)
        ''', (f'-{days} days',))
        match_stats = cursor.fetchone()

        # Detections per day
        cursor.execute(f'''
            SELECT date(created_at) as day, COUNT(*) as count
            FROM detection_records
            WHERE created_at >= datetime('now', ?)
            GROUP BY date(created_at)
            ORDER BY day
        ''', (f'-{days} days',))
        daily = [{'day': row['day'], 'count': row['count']} for row in cursor.fetchall()]

        # Average confidence
        cursor.execute(f'''
            SELECT AVG(confidence_score) as avg_confidence
            FROM detection_records
            WHERE created_at >= datetime('now', ?)
        ''', (f'-{days} days',))
        avg_conf = cursor.fetchone()['avg_confidence'] or 0

    return jsonify({
        'period_days': days,
        'total_detections': total,
        'by_source': by_source,
        'matched': match_stats['matched'] or 0,
        'unmatched': match_stats['unmatched'] or 0,
        'daily_counts': daily,
        'avg_confidence': round(avg_conf, 4)
    })


@history_bp.route('/detections/<int:detection_id>', methods=['DELETE'])
@login_required
def delete_detection(detection_id):
    """Delete a detection record (admin only)."""
    # Check if user is admin
    from models.user import User
    user = User.get_by_id(session['user_id'])
    if not user or user['role'] != 'admin':
        return jsonify({'error': 'Admin access required'}), 403

    with db_transaction() as conn:
        cursor = conn.cursor()
        cursor.execute('DELETE FROM detection_records WHERE id = ?', (detection_id,))
        if cursor.rowcount == 0:
            return jsonify({'error': 'Detection not found'}), 404

    return jsonify({'message': 'Detection record deleted'})


@history_bp.route('/alerts', methods=['GET'])
@login_required
def list_alert_history():
    """List alert history with pagination."""
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', Config.ITEMS_PER_PAGE, type=int)
    status = request.args.get('status', '').strip() or None
    days = request.args.get('days', 0, type=int)

    offset = (page - 1) * per_page

    with get_db_connection() as conn:
        cursor = conn.cursor()

        where_clauses = []
        params = []

        if status:
            where_clauses.append('a.status = ?')
            params.append(status)

        if days > 0:
            where_clauses.append("a.created_at >= datetime('now', ?)")
            params.append(f'-{days} days')

        where_sql = 'WHERE ' + ' AND '.join(where_clauses) if where_clauses else ''

        # Get total count
        cursor.execute(f'SELECT COUNT(*) as count FROM alerts a {where_sql}', params)
        total = cursor.fetchone()['count']

        # Get paginated results
        params.extend([per_page, offset])
        cursor.execute(f'''
            SELECT a.*, mp.name as person_name, mp.photo_path as person_photo
            FROM alerts a
            JOIN missing_persons mp ON a.missing_person_id = mp.id
            {where_sql}
            ORDER BY a.created_at DESC
            LIMIT ? OFFSET ?
        ''', params)
        alerts = cursor.fetchall()

    return jsonify({
        'alerts': [dict(a) for a in alerts],
        'total': total,
        'page': page,
        'per_page': per_page,
        'total_pages': (total + per_page - 1) // per_page
    })


@history_bp.route('/export', methods=['GET'])
@login_required
def export_history():
    """Export detection history as CSV."""
    import csv
    import io
    from flask import Response

    days = request.args.get('days', 30, type=int)
    format_type = request.args.get('format', 'csv').lower()

    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(f'''
            SELECT dr.*, mp.name as matched_person_name
            FROM detection_records dr
            LEFT JOIN missing_persons mp ON dr.matched_person_id = mp.id
            WHERE dr.created_at >= datetime('now', ?)
            ORDER BY dr.created_at DESC
        ''', (f'-{days} days',))
        detections = cursor.fetchall()

    if format_type == 'csv':
        output = io.StringIO()
        if detections:
            writer = csv.DictWriter(output, fieldnames=detections[0].keys())
            writer.writeheader()
            writer.writerows([dict(d) for d in detections])

        return Response(
            output.getvalue(),
            mimetype='text/csv',
            headers={'Content-Disposition': f'attachment; filename=detection_history_{datetime.now().strftime("%Y%m%d")}.csv'}
        )

    return jsonify([dict(d) for d in detections])