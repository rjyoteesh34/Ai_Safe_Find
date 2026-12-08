"""
Reports & Monitoring Module for SAFE FIND system.
Provides dashboard statistics, performance metrics, and export capabilities.
"""

import csv
import io
from datetime import datetime, timedelta
from flask import Blueprint, request, jsonify, session, Response
from models.database import get_db_connection, db_transaction
from config import Config
from modules.auth import login_required

reports_bp = Blueprint('reports', __name__, url_prefix='/api/reports')


class ReportService:
    """Service for generating reports and monitoring metrics."""

    def get_dashboard_stats(self):
        """
        Get summary statistics for main dashboard.

        Returns:
            dict: Key metrics for dashboard cards
        """
        with get_db_connection() as conn:
            cursor = conn.cursor()

            # Total missing persons
            cursor.execute('SELECT COUNT(*) as count FROM missing_persons')
            total_missing = cursor.fetchone()['count']

            # Active cases (not archived)
            cursor.execute("SELECT COUNT(*) as count FROM missing_persons WHERE status != 'archived' OR status IS NULL")
            active_cases = cursor.fetchone()['count']

            # Detections today
            cursor.execute('''
                SELECT COUNT(*) as count FROM detection_records
                WHERE date(created_at) = date('now')
            ''')
            detections_today = cursor.fetchone()['count']

            # Pending alerts
            cursor.execute("SELECT COUNT(*) as count FROM alerts WHERE status = 'pending'")
            pending_alerts = cursor.fetchone()['count']

            # Total detections (all time)
            cursor.execute('SELECT COUNT(*) as count FROM detection_records')
            total_detections = cursor.fetchone()['count']

            # Match rate
            cursor.execute('''
                SELECT
                    SUM(CASE WHEN matched_person_id IS NOT NULL THEN 1 ELSE 0 END) as matched,
                    COUNT(*) as total
                FROM detection_records
            ''')
            match_stats = cursor.fetchone()
            match_rate = (match_stats['matched'] / match_stats['total'] * 100) if match_stats['total'] > 0 else 0

            # Verified matches
            cursor.execute('SELECT COUNT(*) as count FROM detection_records WHERE verified = 1')
            verified_matches = cursor.fetchone()['count']

        return {
            'total_missing_persons': total_missing,
            'active_cases': active_cases,
            'detections_today': detections_today,
            'pending_alerts': pending_alerts,
            'total_detections': total_detections,
            'match_rate': round(match_rate, 2),
            'verified_matches': verified_matches
        }

    def get_detection_stats(self, days=30):
        """
        Get detection statistics over a time period.

        Args:
            days: Number of days to look back

        Returns:
            dict: Daily/weekly/monthly detection counts
        """
        with get_db_connection() as conn:
            cursor = conn.cursor()

            # Detections by day
            cursor.execute(f'''
                SELECT date(created_at) as day, COUNT(*) as count,
                       SUM(CASE WHEN matched_person_id IS NOT NULL THEN 1 ELSE 0 END) as matched
                FROM detection_records
                WHERE created_at >= datetime('now', ?)
                GROUP BY date(created_at)
                ORDER BY day
            ''', (f'-{days} days',))
            daily = cursor.fetchall()

            # Detections by source type
            cursor.execute(f'''
                SELECT source_type, COUNT(*) as count
                FROM detection_records
                WHERE created_at >= datetime('now', ?)
                GROUP BY source_type
            ''', (f'-{days} days',))
            by_source = {row['source_type']: row['count'] for row in cursor.fetchall()}

            # Detections by hour (for heatmap)
            cursor.execute(f'''
                SELECT strftime('%H', created_at) as hour, COUNT(*) as count
                FROM detection_records
                WHERE created_at >= datetime('now', ?)
                GROUP BY hour
                ORDER BY hour
            ''', (f'-{days} days',))
            by_hour = {row['hour']: row['count'] for row in cursor.fetchall()}

            # Weekly summary
            cursor.execute(f'''
                SELECT
                    strftime('%W', created_at) as week,
                    COUNT(*) as total,
                    SUM(CASE WHEN matched_person_id IS NOT NULL THEN 1 ELSE 0 END) as matched
                FROM detection_records
                WHERE created_at >= datetime('now', ?)
                GROUP BY week
                ORDER BY week
            ''', (f'-{days} days',))
            weekly = cursor.fetchall()

        return {
            'period_days': days,
            'daily': [dict(d) for d in daily],
            'by_source': by_source,
            'by_hour': by_hour,
            'weekly': [dict(w) for w in weekly]
        }

    def get_performance_metrics(self, days=30):
        """
        Get system performance metrics.

        Args:
            days: Period for metrics

        Returns:
            dict: Accuracy, response time, false positive rate
        """
        with get_db_connection() as conn:
            cursor = conn.cursor()

            # Total detections in period
            cursor.execute(f'''
                SELECT COUNT(*) as total
                FROM detection_records
                WHERE created_at >= datetime('now', ?)
            ''', (f'-{days} days',))
            total = cursor.fetchone()['total']

            # Matched detections
            cursor.execute(f'''
                SELECT COUNT(*) as count
                FROM detection_records
                WHERE created_at >= datetime('now', ?)
                  AND matched_person_id IS NOT NULL
            ''', (f'-{days} days',))
            matched = cursor.fetchone()['count']

            # Verified true positives
            cursor.execute(f'''
                SELECT COUNT(*) as count
                FROM detection_records
                WHERE created_at >= datetime('now', ?)
                  AND verified = 1
            ''', (f'-{days} days',))
            true_positives = cursor.fetchone()['count']

            # Verified false positives
            cursor.execute(f'''
                SELECT COUNT(*) as count
                FROM detection_records
                WHERE created_at >= datetime('now', ?)
                  AND verified = 0
            ''', (f'-{days} days',))
            false_positives = cursor.fetchone()['count']

            # False negatives (missed matches - detections with no match but should have)
            # Proxy: detections with faces but no match
            cursor.execute(f'''
                SELECT COUNT(*) as count
                FROM detection_records
                WHERE created_at >= datetime('now', ?)
                  AND detected_faces > 0
                  AND matched_person_id IS NULL
            ''', (f'-{days} days',))
            false_negatives = cursor.fetchone()['count']

            # True negatives (correctly no match)
            cursor.execute(f'''
                SELECT COUNT(*) as count
                FROM detection_records
                WHERE created_at >= datetime('now', ?)
                  AND detected_faces = 0
                  AND matched_person_id IS NULL
            ''', (f'-{days} days',))
            true_negatives = cursor.fetchone()['count']

            # Average confidence score
            cursor.execute(f'''
                SELECT AVG(confidence_score) as avg_conf
                FROM detection_records
                WHERE created_at >= datetime('now', ?)
            ''', (f'-{days} days',))
            avg_confidence = cursor.fetchone()['avg_conf'] or 0

            # Average similarity score for matches
            cursor.execute(f'''
                SELECT AVG(similarity_score) as avg_sim
                FROM detection_records
                WHERE created_at >= datetime('now', ?)
                  AND similarity_score IS NOT NULL
            ''', (f'-{days} days',))
            avg_similarity = cursor.fetchone()['avg_sim'] or 0

            # Alert resolution time (avg time from creation to acknowledgment)
            cursor.execute(f'''
                SELECT AVG(julianday(acknowledged_at) - julianday(created_at)) * 24 * 60 as avg_minutes
                FROM alerts
                WHERE created_at >= datetime('now', ?)
                  AND acknowledged_at IS NOT NULL
            ''', (f'-{days} days',))
            avg_response_time = cursor.fetchone()['avg_minutes'] or 0

        # Calculate metrics
        precision = true_positives / (true_positives + false_positives) if (true_positives + false_positives) > 0 else 0
        recall = true_positives / (true_positives + false_negatives) if (true_positives + false_negatives) > 0 else 0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0
        accuracy = (true_positives + true_negatives) / total if total > 0 else 0
        false_positive_rate = false_positives / (false_positives + true_negatives) if (false_positives + true_negatives) > 0 else 0
        match_rate = matched / total if total > 0 else 0

        return {
            'period_days': days,
            'total_detections': total,
            'matched_detections': matched,
            'match_rate': round(match_rate * 100, 2),
            'true_positives': true_positives,
            'false_positives': false_positives,
            'false_negatives': false_negatives,
            'true_negatives': true_negatives,
            'precision': round(precision, 4),
            'recall': round(recall, 4),
            'f1_score': round(f1, 4),
            'accuracy': round(accuracy, 4),
            'false_positive_rate': round(false_positive_rate, 4),
            'avg_confidence': round(avg_confidence, 4),
            'avg_similarity': round(avg_similarity, 4),
            'avg_response_time_minutes': round(avg_response_time, 2)
        }

    def get_confusion_matrix(self, days=30):
        """
        Get confusion matrix data for visualization.

        Returns:
            dict: Matrix values for plotting
        """
        with get_db_connection() as conn:
            cursor = conn.cursor()

            cursor.execute(f'''
                SELECT
                    SUM(CASE WHEN verified = 1 AND matched_person_id IS NOT NULL THEN 1 ELSE 0 END) as tp,
                    SUM(CASE WHEN verified = 0 AND matched_person_id IS NOT NULL THEN 1 ELSE 0 END) as fp,
                    SUM(CASE WHEN verified = 0 AND matched_person_id IS NULL AND detected_faces > 0 THEN 1 ELSE 0 END) as fn,
                    SUM(CASE WHEN verified = 1 AND matched_person_id IS NULL THEN 1 ELSE 0 END) as tn
                FROM detection_records
                WHERE created_at >= datetime('now', ?)
            ''', (f'-{days} days',))

            result = cursor.fetchone()

        return {
            'true_positive': result['tp'] or 0,
            'false_positive': result['fp'] or 0,
            'false_negative': result['fn'] or 0,
            'true_negative': result['tn'] or 0
        }

    def export_detections_csv(self, filters=None):
        """
        Export detection records as CSV.

        Args:
            filters: dict with optional keys: days, source_type, matched_only

        Returns:
            CSV string
        """
        filters = filters or {}
        days = filters.get('days', 30)
        source_type = filters.get('source_type')
        matched_only = filters.get('matched_only', False)

        with get_db_connection() as conn:
            cursor = conn.cursor()

            where_clauses = [f"dr.created_at >= datetime('now', '-{days} days')"]
            params = []

            if source_type:
                where_clauses.append('dr.source_type = ?')
                params.append(source_type)

            if matched_only:
                where_clauses.append('dr.matched_person_id IS NOT NULL')

            where_sql = 'WHERE ' + ' AND '.join(where_clauses)

            cursor.execute(f'''
                SELECT
                    dr.id,
                    dr.source_type,
                    dr.source_path,
                    dr.detected_faces,
                    dr.matched_person_id,
                    mp.name as matched_person_name,
                    dr.similarity_score,
                    dr.confidence_score,
                    dr.detection_data,
                    dr.created_at,
                    dr.verified
                FROM detection_records dr
                LEFT JOIN missing_persons mp ON dr.matched_person_id = mp.id
                {where_sql}
                ORDER BY dr.created_at DESC
            ''', params)

            detections = cursor.fetchall()

        output = io.StringIO()
        if detections:
            writer = csv.DictWriter(output, fieldnames=detections[0].keys())
            writer.writeheader()
            writer.writerows([dict(d) for d in detections])

        return output.getvalue()

    def generate_missing_person_report(self, person_id):
        """
        Generate a detailed report for a specific missing person.

        Args:
            person_id: ID of the missing person

        Returns:
            dict: Complete case report data
        """
        with get_db_connection() as conn:
            cursor = conn.cursor()

            # Person details
            cursor.execute('''
                SELECT mp.*, u.username as registered_by_name
                FROM missing_persons mp
                LEFT JOIN users u ON mp.registered_by = u.id
                WHERE mp.id = ?
            ''', (person_id,))
            person = cursor.fetchone()

            if not person:
                return None

            # Embeddings
            cursor.execute('''
                SELECT * FROM facial_embeddings WHERE missing_person_id = ?
            ''', (person_id,))
            embeddings = cursor.fetchall()

            # Detections for this person
            cursor.execute('''
                SELECT dr.*, a.status as alert_status, a.created_at as alert_created
                FROM detection_records dr
                LEFT JOIN alerts a ON dr.id = a.detection_record_id
                WHERE dr.matched_person_id = ?
                ORDER BY dr.created_at DESC
            ''', (person_id,))
            detections = cursor.fetchall()

            # Alerts for this person
            cursor.execute('''
                SELECT a.*, dr.source_type, dr.source_path, dr.confidence_score
                FROM alerts a
                JOIN detection_records dr ON a.detection_record_id = dr.id
                WHERE a.missing_person_id = ?
                ORDER BY a.created_at DESC
            ''', (person_id,))
            alerts = cursor.fetchall()

        return {
            'person': dict(person),
            'embeddings_count': len(embeddings),
            'detections': [dict(d) for d in detections],
            'alerts': [dict(a) for a in alerts],
            'generated_at': datetime.now().isoformat()
        }

    def get_system_health(self):
        """
        Get system health metrics.

        Returns:
            dict: Database size, model status, disk space
        """
        import os
        import shutil

        # Database size
        db_path = Config.DATABASE_PATH
        db_size = os.path.getsize(db_path) if os.path.exists(db_path) else 0

        # Upload folder size
        upload_dir = os.path.join(os.path.dirname(__file__), '..', Config.UPLOAD_FOLDER)
        upload_size = 0
        if os.path.exists(upload_dir):
            for root, dirs, files in os.walk(upload_dir):
                for f in files:
                    upload_size += os.path.getsize(os.path.join(root, f))

        # Disk space
        total, used, free = shutil.disk_usage('/')

        return {
            'database_size_bytes': db_size,
            'database_size_mb': round(db_size / (1024 * 1024), 2),
            'upload_size_bytes': upload_size,
            'upload_size_mb': round(upload_size / (1024 * 1024), 2),
            'disk_total_gb': round(total / (1024**3), 2),
            'disk_used_gb': round(used / (1024**3), 2),
            'disk_free_gb': round(free / (1024**3), 2),
            'disk_usage_percent': round(used / total * 100, 1)
        }


@reports_bp.route('/dashboard', methods=['GET'])
@login_required
def dashboard_stats():
    """Get dashboard statistics."""
    service = ReportService()
    stats = service.get_dashboard_stats()
    return jsonify(stats)


@reports_bp.route('/detections', methods=['GET'])
@login_required
def detection_statistics():
    """Get detection statistics."""
    days = request.args.get('days', 30, type=int)
    service = ReportService()
    stats = service.get_detection_stats(days)
    return jsonify(stats)


@reports_bp.route('/performance', methods=['GET'])
@login_required
def performance_metrics():
    """Get performance metrics."""
    days = request.args.get('days', 30, type=int)
    service = ReportService()
    metrics = service.get_performance_metrics(days)
    return jsonify(metrics)


@reports_bp.route('/confusion-matrix', methods=['GET'])
@login_required
def confusion_matrix():
    """Get confusion matrix data."""
    days = request.args.get('days', 30, type=int)
    service = ReportService()
    matrix = service.get_confusion_matrix(days)
    return jsonify(matrix)


@reports_bp.route('/export', methods=['GET'])
@login_required
def export_csv():
    """Export detections as CSV."""
    days = request.args.get('days', 30, type=int)
    source_type = request.args.get('source_type', '').strip() or None
    matched_only = request.args.get('matched_only', 'false').lower() == 'true'

    service = ReportService()
    csv_data = service.export_detections_csv({
        'days': days,
        'source_type': source_type,
        'matched_only': matched_only
    })

    filename = f'detections_export_{datetime.now().strftime("%Y%m%d")}.csv'
    return Response(
        csv_data,
        mimetype='text/csv',
        headers={'Content-Disposition': f'attachment; filename={filename}'}
    )


@reports_bp.route('/person/<int:person_id>', methods=['GET'])
@login_required
def person_report(person_id):
    """Generate missing person report."""
    service = ReportService()
    report = service.generate_missing_person_report(person_id)
    if not report:
        return jsonify({'error': 'Missing person not found'}), 404
    return jsonify(report)


@reports_bp.route('/health', methods=['GET'])
@login_required
def system_health():
    """Get system health metrics."""
    service = ReportService()
    health = service.get_system_health()
    return jsonify(health)


if __name__ == '__main__':
    # Test report service
    service = ReportService()
    print("Dashboard Stats:", service.get_dashboard_stats())
    print("Detection Stats:", service.get_detection_stats(7))
    print("Performance:", service.get_performance_metrics(7))
    print("Health:", service.get_system_health())
