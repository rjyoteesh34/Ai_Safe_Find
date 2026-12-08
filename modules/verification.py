"""
Match Verification Module for SAFE FIND system.
Handles manual review of possible face matches.
"""

from flask import Blueprint, request, jsonify, session
from models.database import get_db_connection, db_transaction
from config import Config
from modules.auth import login_required

verification_bp = Blueprint('verification', __name__, url_prefix='/api/verification')


class VerificationService:
    """Service for verifying face matches."""

    def verify_match(self, detection_id, reviewer_id, is_correct):
        """
        Manually verify a detection match.

        Args:
            detection_id: ID of the detection record
            reviewer_id: ID of the user verifying
            is_correct: True if match is correct, False if false positive

        Returns:
            bool: Success status
        """
        with db_transaction() as conn:
            cursor = conn.cursor()

            # Update detection record
            cursor.execute('''
                UPDATE detection_records
                SET verified = ?, verified_by = ?, verified_at = CURRENT_TIMESTAMP
                WHERE id = ?
            ''', (1 if is_correct else 0, reviewer_id, detection_id))

            if cursor.rowcount == 0:
                return False

            # Get the alert for this detection
            cursor.execute('SELECT id FROM alerts WHERE detection_record_id = ?', (detection_id,))
            alert = cursor.fetchone()

            if alert:
                # Update alert status
                status = 'resolved' if is_correct else 'false_positive'
                cursor.execute('''
                    UPDATE alerts
                    SET status = ?, acknowledged_by = ?, acknowledged_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                ''', (status, reviewer_id, alert['id']))

        return True

    def get_verification_stats(self):
        """
        Get counts of candidate matches by review status.

        Returns:
            dict: Reviewer-confirmed, rejected, and pending candidate counts.
        """
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT
                    SUM(CASE WHEN verified = 1 THEN 1 ELSE 0 END) AS confirmed,
                    SUM(CASE WHEN verified = 0 THEN 1 ELSE 0 END) AS rejected,
                    SUM(CASE WHEN verified IS NULL THEN 1 ELSE 0 END) AS pending
                FROM detection_records
                WHERE matched_person_id IS NOT NULL
            ''')
            counts = cursor.fetchone()
        confirmed = counts['confirmed'] or 0
        rejected = counts['rejected'] or 0
        pending = counts['pending'] or 0

        return {
            'candidate_reviews_completed': confirmed + rejected,
            'matches_confirmed': confirmed,
            'candidates_rejected': rejected,
            'candidate_reviews_pending': pending
        }

    def get_pending_verifications(self, limit=50, offset=0):
        """
        Get detections pending manual verification.

        Args:
            limit: Max results
            offset: Pagination offset

        Returns:
            List of detection records needing review
        """
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT dr.*, mp.name as matched_person_name, mp.photo_path as matched_person_photo
                FROM detection_records dr
                LEFT JOIN missing_persons mp ON dr.matched_person_id = mp.id
                WHERE dr.matched_person_id IS NOT NULL
                  AND dr.verified IS NULL
                ORDER BY dr.created_at DESC
                LIMIT ? OFFSET ?
            ''', (limit, offset))
            detections = cursor.fetchall()

            cursor.execute('''
                SELECT COUNT(*) as count
                FROM detection_records
                WHERE matched_person_id IS NOT NULL AND verified IS NULL
            ''')
            total = cursor.fetchone()['count']

        return {
            'detections': [dict(d) for d in detections],
            'total': total,
            'limit': limit,
            'offset': offset
        }


@verification_bp.route('/verify', methods=['POST'])
@login_required
def verify_match():
    """Manually verify a detection match."""
    data = request.get_json() or {}
    detection_id = data.get('detection_id')
    is_correct = data.get('is_correct')

    if type(detection_id) is not int or detection_id < 1:
        return jsonify({'error': 'A valid detection_id is required'}), 400
    if not isinstance(is_correct, bool):
        return jsonify({'error': 'is_correct must be true or false'}), 400

    service = VerificationService()
    success = service.verify_match(detection_id, session['user_id'], is_correct)

    if success:
        return jsonify({'message': f'Match marked as {"correct" if is_correct else "false positive"}'})
    return jsonify({'error': 'Detection not found'}), 404


@verification_bp.route('/auto-verify/<int:detection_id>', methods=['POST'])
@login_required
def auto_verify(detection_id):
    """Prevent similarity thresholds from being recorded as human verification."""
    return jsonify({
        'error': 'Automatic verification is disabled. A reviewer must manually verify possible matches.'
    }), 409


@verification_bp.route('/stats', methods=['GET'])
@login_required
def verification_stats():
    """Get verification statistics."""
    service = VerificationService()
    stats = service.get_verification_stats()
    return jsonify(stats)


@verification_bp.route('/pending', methods=['GET'])
@login_required
def pending_verifications():
    """Get detections pending verification."""
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', Config.ITEMS_PER_PAGE, type=int)
    offset = (page - 1) * per_page

    service = VerificationService()
    result = service.get_pending_verifications(per_page, offset)

    return jsonify({
        'detections': result['detections'],
        'total': result['total'],
        'page': page,
        'per_page': per_page,
        'total_pages': (result['total'] + per_page - 1) // per_page
    })


@verification_bp.route('/detection/<int:detection_id>', methods=['GET'])
@login_required
def get_detection_for_verification(detection_id):
    """Get detailed detection info for verification review."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT dr.*, mp.name as matched_person_name, mp.photo_path as matched_person_photo,
                   mp.age, mp.gender, mp.last_seen_location, mp.contact_info
            FROM detection_records dr
            LEFT JOIN missing_persons mp ON dr.matched_person_id = mp.id
            WHERE dr.id = ?
        ''', (detection_id,))
        detection = cursor.fetchone()

    if not detection:
        return jsonify({'error': 'Detection not found'}), 404

    return jsonify(dict(detection))


if __name__ == '__main__':
    # Test verification
    service = VerificationService()
    stats = service.get_verification_stats()
    print(f"Verification Stats: {stats}")

    pending = service.get_pending_verifications()
    print(f"Pending: {pending['total']} detections")
