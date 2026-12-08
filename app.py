"""
SAFE FIND: AI-based Missing Person Detection and Alert System
Flask application entry point.
"""

import os
from flask import Flask, render_template, jsonify, request, session, redirect, url_for
from config import config, Config
from models.database import get_db_connection, init_db

# Import all module blueprints
from modules.auth import auth_bp
from modules.registration import registration_bp, persons_bp
from modules.alerts import alerts_bp
from modules.history import history_bp
from modules.verification import verification_bp
from modules.reports import reports_bp
from modules.realtime import realtime_bp_api, detection_bp


def create_app(config_name=None):
    """Create and configure the Flask application."""
    if config_name is None:
        config_name = os.environ.get('FLASK_ENV', 'default')

    app = Flask(__name__,
                template_folder='templates',
                static_folder='static')
    app.config.from_object(config[config_name])
    if config_name == 'production' and not app.config.get('SECRET_KEY'):
        raise RuntimeError('Set SECRET_KEY to a strong random value before using the production configuration.')

    # Ensure upload directory exists
    os.makedirs(os.path.join(app.root_path, Config.UPLOAD_FOLDER), exist_ok=True)

    # Initialize database
    with app.app_context():
        init_db(allow_demo_admin=config_name != 'production')

    # Register blueprints
    app.register_blueprint(auth_bp)
    app.register_blueprint(registration_bp)
    app.register_blueprint(persons_bp)
    app.register_blueprint(alerts_bp)
    app.register_blueprint(history_bp)
    app.register_blueprint(verification_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(realtime_bp_api)
    app.register_blueprint(detection_bp)

    # Main routes
    @app.route('/')
    def index():
        """Main dashboard page."""
        if not session.get('user_id'):
            return render_template('index.html')
        return render_template('dashboard.html')

    @app.route('/login')
    def login_page():
        """Login page."""
        return render_template('login.html')

    @app.route('/register')
    def register_page():
        """Registration page."""
        return render_template('register.html')

    @app.route('/dashboard')
    def dashboard_page():
        """Dashboard page (requires login)."""
        if not session.get('user_id'):
            return render_template('login.html'), 401
        return render_template('dashboard.html')

    @app.route('/profile')
    def profile_page():
        """Show the signed-in user's account and SAFE FIND activity."""
        user_id = session.get('user_id')
        if not user_id:
            return redirect(url_for('login_page'))

        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT id, username, email, role, created_at, last_login
                FROM users
                WHERE id = ?
            ''', (user_id,))
            user_row = cursor.fetchone()
            if not user_row:
                session.clear()
                return redirect(url_for('login_page'))

            def count(query, params=()):
                cursor.execute(query, params)
                return cursor.fetchone()[0]

            stats = {
                'registered_cases': count(
                    'SELECT COUNT(*) FROM missing_persons WHERE registered_by = ?',
                    (user_id,),
                ),
                'reviews_completed': count(
                    'SELECT COUNT(*) FROM detection_records WHERE verified_by = ?',
                    (user_id,),
                ),
                'alerts_handled': count(
                    'SELECT COUNT(*) FROM alerts WHERE acknowledged_by = ?',
                    (user_id,),
                ),
                'total_cases': count('SELECT COUNT(*) FROM missing_persons'),
                'active_cases': count(
                    "SELECT COUNT(*) FROM missing_persons WHERE status = 'active'"
                ),
                'total_detections': count('SELECT COUNT(*) FROM detection_records'),
                'pending_alerts': count(
                    "SELECT COUNT(*) FROM alerts WHERE status = 'pending'"
                ),
                'verified_matches': count(
                    'SELECT COUNT(*) FROM detection_records '
                    'WHERE verified = 1 AND matched_person_id IS NOT NULL'
                ),
            }

            cursor.execute('''
                SELECT dr.id, dr.source_type, dr.created_at, dr.similarity_score,
                       dr.verified, mp.name AS person_name
                FROM detection_records dr
                LEFT JOIN missing_persons mp ON mp.id = dr.matched_person_id
                ORDER BY dr.created_at DESC, dr.id DESC
                LIMIT 6
            ''')
            recent_detections = [dict(row) for row in cursor.fetchall()]

            cursor.execute('''
                SELECT dr.id, dr.source_type, dr.created_at, dr.verified_at,
                       dr.verified, dr.similarity_score, mp.name AS person_name
                FROM detection_records dr
                LEFT JOIN missing_persons mp ON mp.id = dr.matched_person_id
                WHERE dr.verified_by = ? AND dr.verified_at IS NOT NULL
                ORDER BY dr.verified_at DESC, dr.id DESC
                LIMIT 6
            ''', (user_id,))
            recent_verifications = [dict(row) for row in cursor.fetchall()]

            cursor.execute('''
                SELECT a.id, a.status, a.alert_type, a.created_at, mp.name AS person_name,
                       dr.source_type, dr.similarity_score
                FROM alerts a
                JOIN missing_persons mp ON mp.id = a.missing_person_id
                JOIN detection_records dr ON dr.id = a.detection_record_id
                ORDER BY a.created_at DESC, a.id DESC
                LIMIT 6
            ''')
            recent_alerts = [dict(row) for row in cursor.fetchall()]

        return render_template(
            'profile.html',
            user=dict(user_row),
            stats=stats,
            recent_detections=recent_detections,
            recent_verifications=recent_verifications,
            recent_alerts=recent_alerts,
        )

    @app.route('/persons')
    def persons_page():
        """Missing persons management page."""
        return render_template('persons.html')

    @app.route('/detections')
    def detections_page():
        """Detection history page."""
        return render_template('detections.html')

    @app.route('/alerts')
    def alerts_page():
        """Alerts page."""
        return render_template('alerts.html')

    @app.route('/realtime')
    def realtime_page():
        """Real-time detection page."""
        return redirect(url_for('detection.detection_index'))

    @app.route('/reports')
    def reports_page():
        """Reports page."""
        return render_template('reports.html')

    @app.route('/settings')
    def settings_page():
        """Settings page."""
        return render_template('settings.html')

    # API health check
    @app.route('/api/health')
    def health_check():
        """Health check endpoint."""
        return jsonify({
            'status': 'healthy',
            'service': 'SAFE FIND',
            'version': '1.0.0'
        })

    # API info
    @app.route('/api/info')
    def api_info():
        """API information endpoint."""
        return jsonify({
            'name': 'SAFE FIND API',
            'version': '1.0.0',
            'description': 'AI-based Missing Person Detection and Alert System',
            'endpoints': {
                'auth': '/api/auth/*',
                'registration': '/api/registration/*',
                'alerts': '/api/alerts/*',
                'history': '/api/history/*',
                'verification': '/api/verification/*',
                'reports': '/api/reports/*'
            }
        })

    # Error handlers
    @app.errorhandler(404)
    def not_found(e):
        return jsonify({'error': 'Not found'}), 404

    @app.errorhandler(500)
    def internal_error(e):
        return jsonify({'error': 'Internal server error'}), 500

    return app


if __name__ == '__main__':
    app = create_app()
    app.run(host='0.0.0.0', port=5000, debug=True)