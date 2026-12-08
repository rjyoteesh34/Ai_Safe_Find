#!/usr/bin/env python3
"""
Test Data Creation Script for SAFE FIND System
Creates sample data for testing the system functionality.
"""

import os
import sys
import sqlite3
import hashlib
import secrets
import requests
from datetime import datetime

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import Config
from models.database import init_db, db_transaction
from models.user import User
import numpy as np


def create_test_user(username='testuser', email='test@test.com', password='testpass123', role='user'):
    """Create a test user."""
    existing_user = User.get_by_username(username)
    if existing_user:
        print(f"  Reusing existing user ID: {existing_user['id']}")
        return existing_user['id']

    print(f"Creating test user: {username}")
    user_id = User.create(username, email, password, role)
    print(f"  Created user ID: {user_id}")
    return user_id


def create_test_missing_person(name, age, gender, last_seen_location, last_seen_date, contact_info, description):
    """Create a test missing person record."""
    with db_transaction() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO missing_persons
            (name, age, gender, last_seen_location, last_seen_date, contact_info, description, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'active', CURRENT_TIMESTAMP)
        ''', (name, age, gender, last_seen_location, last_seen_date, contact_info, description))
        person_id = cursor.lastrowid
    print(f"  Created missing person: {name} (ID: {person_id})")
    return person_id


def create_test_embedding(person_id):
    """Create a test embedding for a person."""
    # Generate a random 512-d embedding (normalized)
    embedding = np.random.randn(512).astype(np.float32)
    embedding = embedding / np.linalg.norm(embedding)
    
    blob = embedding.tobytes()
    
    with db_transaction() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO facial_embeddings (missing_person_id, embedding, created_at)
            VALUES (?, ?, CURRENT_TIMESTAMP)
        ''', (person_id, blob))
    print(f"  Created test embedding for person ID: {person_id}")


def main():
    """Create all test data."""
    print("=" * 50)
    print("SAFE FIND Test Data Creation Script")
    print("=" * 50)
    
    # Initialize database
    print("\nInitializing database...")
    init_db()
    
    # Create admin user
    print("\nCreating test users...")
    admin_id = create_test_user('admin', 'admin@safefind.local', 'admin123', 'admin')
    
    # Create officer user
    officer_id = create_test_user('officer', 'officer@safefind.local', 'officer123', 'user')
    
    # Create regular user
    user_id = create_test_user('testuser', 'test@test.com', 'testpass123', 'user')
    
    # Create test missing persons
    print("\nCreating test missing persons...")
    persons = [
        {
            'name': 'John Smith',
            'age': 32,
            'gender': 'male',
            'last_seen_location': 'Riverside Park, Mumbai',
            'last_seen_date': '2024-01-15',
            'contact_info': ' spouse: +91 98765 43210',
            'description': 'Height: 5\'10", Build: Athletic, Brown hair, Blue eyes. Last seen wearing blue jacket.'
        },
        {
            'name': 'Priya Sharma',
            'age': 28,
            'gender': 'female',
            'last_seen_location': 'Connaught Place, Delhi',
            'last_seen_date': '2024-01-10',
            'contact_info': 'Brother: +91 91234 56789',
            'description': 'Height: 5\'4", Build:slim, Black hair in ponytail, wearing red sari.'
        },
        {
            'name': 'Raj Kumar',
            'age': 45,
            'gender': 'male',
            'last_seen_location': 'New Delhi Railway Station',
            'last_seen_date': '2024-01-20',
            'contact_info': 'Wife: +91 98123 45678',
            'description': 'Height: 6\'0", Build: stocky, Grey hair, wearing spectacles, brown coat.'
        }
    ]
    
    person_ids = []
    for p in persons:
        person_id = create_test_missing_person(**p)
        person_ids.append(person_id)
    
    # Create test embeddings
    print("\nCreating test embeddings...")
    for pid in person_ids:
        create_test_embedding(pid)
    
    # Create test detection record
    print("\nCreating test detection records...")
    with db_transaction() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO detection_records
            (source_type, source_path, detected_faces, matched_person_id, similarity_score, confidence_score, detection_data, verified)
            VALUES (?, ?, ?, ?, ?, ?, ?, 1)
        ''', ('webcam', 'camera_0', 1, person_ids[0], 0.85, 0.92, '{"bbox": [100, 100, 200, 200]}'))
        detection_id = cursor.lastrowid
        
        cursor.execute('''
            INSERT INTO alerts
            (detection_record_id, missing_person_id, alert_type, status, message, created_at)
            VALUES (?, ?, ?, 'resolved', ?, CURRENT_TIMESTAMP)
        ''', (detection_id, person_ids[0], 'match', 'Match confirmed for John Smith (85% similarity)'))
    
    print(f"  Created test detection and alert records")
    
    print("\n" + "=" * 50)
    print("Test data creation complete!")
    print("=" * 50)
    print("\nLogin credentials:")
    print("  Admin: admin / admin123")
    print("  Officer: officer / officer123")
    print("  User: testuser / testpass123")
    print("\nStart the app with: flask run --host=0.0.0.0 --port=5000")


if __name__ == '__main__':
    main()
