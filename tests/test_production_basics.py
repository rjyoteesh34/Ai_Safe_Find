import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from config import Config, config
from models.database import get_db_connection, init_db


class IsolatedDatabaseTestCase(unittest.TestCase):
    def setUp(self):
        self.original_database_path = Config.DATABASE_PATH
        self.temp_dir = tempfile.TemporaryDirectory(prefix='safefind-test-')
        Config.DATABASE_PATH = str(Path(self.temp_dir.name) / 'test.db')

    def tearDown(self):
        Config.DATABASE_PATH = self.original_database_path
        self.temp_dir.cleanup()


class DatabaseConnectionTests(IsolatedDatabaseTestCase):
    def test_connection_closes_after_context_exit(self):
        with get_db_connection() as connection:
            connection.execute('SELECT 1')

        with self.assertRaises(sqlite3.ProgrammingError):
            connection.execute('SELECT 1')


class ProductionBootstrapTests(IsolatedDatabaseTestCase):
    def test_production_requires_and_uses_explicit_admin_credentials(self):
        with patch.dict(os.environ, {
            'ADMIN_USERNAME': '',
            'ADMIN_EMAIL': '',
            'ADMIN_INITIAL_PASSWORD': '',
        }):
            with self.assertRaisesRegex(RuntimeError, 'initial admin'):
                init_db(allow_demo_admin=False)

        with patch.dict(os.environ, {
            'ADMIN_USERNAME': 'project-admin',
            'ADMIN_EMAIL': 'project-admin@safefind.local',
            'ADMIN_INITIAL_PASSWORD': 'Long-Initial-Password-123!',
        }):
            init_db(allow_demo_admin=False)

        with get_db_connection() as connection:
            admin = connection.execute(
                'SELECT username, role FROM users WHERE role = ?',
                ('admin',),
            ).fetchone()
        self.assertEqual(admin['username'], 'project-admin')

    def test_production_rotates_the_demo_admin_password(self):
        with patch.dict(os.environ, {
            'ADMIN_USERNAME': 'admin',
            'ADMIN_EMAIL': 'admin@safefind.local',
            'ADMIN_INITIAL_PASSWORD': 'admin123',
        }):
            init_db()

        with patch.dict(os.environ, {'ADMIN_INITIAL_PASSWORD': ''}):
            with self.assertRaisesRegex(RuntimeError, 'demo admin password'):
                init_db(allow_demo_admin=False)

        with patch.dict(os.environ, {'ADMIN_INITIAL_PASSWORD': 'Replacement-Admin-123!'}):
            init_db(allow_demo_admin=False)

        from models.user import User
        self.assertIsNotNone(User.authenticate('admin', 'Replacement-Admin-123!'))


class ProductionConfigTests(unittest.TestCase):
    def test_production_requires_secret_key(self):
        from app import create_app

        production_config = config['production']
        original_secret_key = production_config.SECRET_KEY
        production_config.SECRET_KEY = None
        try:
            with self.assertRaisesRegex(RuntimeError, 'SECRET_KEY'):
                create_app('production')
        finally:
            production_config.SECRET_KEY = original_secret_key


class RegistrationAuthorizationTests(IsolatedDatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.environment_patch = patch.dict(os.environ, {
            'ADMIN_USERNAME': 'admin',
            'ADMIN_EMAIL': 'admin@safefind.local',
            'ADMIN_INITIAL_PASSWORD': 'admin123',
        })
        self.environment_patch.start()
        from app import create_app

        self.app = create_app('development')
        self.app.config['TESTING'] = True
        self.client = self.app.test_client()

    def tearDown(self):
        self.client = None
        self.app = None
        self.environment_patch.stop()
        super().tearDown()

    def test_public_registration_cannot_assign_admin_role(self):
        response = self.client.post('/api/auth/register', json={
            'username': 'role-test-user',
            'email': 'role-test-user@safefind.local',
            'password': 'Strong-Test-Password-123!',
            'role': 'admin',
        })

        self.assertEqual(response.status_code, 201)
        with get_db_connection() as connection:
            user = connection.execute(
                'SELECT role FROM users WHERE username = ?',
                ('role-test-user',),
            ).fetchone()
        self.assertEqual(user['role'], 'user')

    def test_manual_verification_requires_an_explicit_boolean_decision(self):
        with self.client.session_transaction() as session:
            session['user_id'] = 1

        missing_decision = self.client.post(
            '/api/verification/verify',
            json={'detection_id': 1},
        )
        string_decision = self.client.post(
            '/api/verification/verify',
            json={'detection_id': 1, 'is_correct': 'false'},
        )

        self.assertEqual(missing_decision.status_code, 400)
        self.assertEqual(string_decision.status_code, 400)

    def test_similarity_threshold_cannot_automatically_verify_a_match(self):
        with self.client.session_transaction() as session:
            session['user_id'] = 1

        response = self.client.post('/api/verification/auto-verify/1')

        self.assertEqual(response.status_code, 409)
        self.assertIn('manually verify', response.get_json()['error'])

    def test_verification_stats_report_review_counts_not_model_accuracy(self):
        with self.client.session_transaction() as session:
            session['user_id'] = 1

        response = self.client.get('/api/verification/stats')
        stats = response.get_json()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(stats['candidate_reviews_completed'], 0)
        self.assertEqual(stats['candidate_reviews_pending'], 0)
        self.assertNotIn('accuracy', stats)
        self.assertNotIn('precision', stats)


if __name__ == '__main__':
    unittest.main()
