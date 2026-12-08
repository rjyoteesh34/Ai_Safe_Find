"""
Missing Person Registration Module for SAFE FIND system.
Handles CRUD operations for missing person records.
"""

import os
import json
from datetime import datetime
from flask import Blueprint, request, jsonify, session, current_app, render_template, redirect, url_for, flash, abort
from werkzeug.utils import secure_filename
from models.database import get_db_connection, db_transaction
from config import Config
from modules.auth import login_required
from modules.detection import FaceDetector
from modules.extraction import FaceExtractor
from modules.matching import store_embedding

# API Blueprint
registration_bp = Blueprint('registration_api', __name__, url_prefix='/api/registration')

# Web Blueprint
persons_bp = Blueprint('persons', __name__, url_prefix='/persons')

# Initialize detectors for embedding extraction
detector = FaceDetector()
extractor = FaceExtractor()


def allowed_file(filename):
    """Check if file extension is allowed."""
    if '.' not in filename:
        return False
    ext = filename.rsplit('.', 1)[1].lower()
    return ext in Config.ALLOWED_EXTENSIONS or ext in ['jpg', 'jpeg', 'png']


def process_uploaded_photo(photo_file, person_name):
    """Process an uploaded photo: detect faces, extract embeddings, save photo."""
    if not photo_file or not photo_file.filename:
        return None, None, []

    # Validate file type
    if not allowed_file(photo_file.filename):
        return None, "Invalid file type", []

    # Save photo
    filename = secure_filename(photo_file.filename)
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    # Add a unique identifier for multiple uploads
    unique_id = f"{timestamp}_{person_name[:20].replace(' ', '_')}_{os.getpid()}"
    filename = f"{unique_id}_{filename}"
    upload_dir = os.path.join(current_app.root_path, Config.UPLOAD_FOLDER)
    os.makedirs(upload_dir, exist_ok=True)
    filepath = os.path.join(upload_dir, filename)
    photo_file.save(filepath)
    photo_path = os.path.join(Config.UPLOAD_FOLDER, filename)

    # Detect faces and extract embeddings
    faces = detector.detect_and_crop(filepath)
    embeddings = []

    for i, (face_crop, bbox, confidence) in enumerate(faces):
        embedding = extractor.extract_embedding(face_crop)
        if embedding is not None:
            embeddings.append({
                'embedding': embedding,
                'bbox': bbox,
                'confidence': confidence
            })

    return photo_path, filepath, embeddings


# === API Routes ===

@registration_bp.route('/persons', methods=['POST'])
@login_required
def create_missing_person():
    """Register a new missing person."""
    # Handle multipart form data (with file upload)
    if request.content_type and 'multipart/form-data' in request.content_type:
        data = request.form.to_dict()
        photo = request.files.get('photo')
    else:
        data = request.get_json() or {}
        photo = None

    # Validate required fields
    name = data.get('name', '').strip()
    if not name:
        return jsonify({'error': 'Name is required'}), 400

    try:
        age = int(data.get('age')) if data.get('age') else None
    except (ValueError, TypeError):
        age = None

    gender = data.get('gender', '').strip() or None
    last_seen_location = data.get('last_seen_location', '').strip() or None
    last_seen_date = data.get('last_seen_date', '').strip() or None
    last_seen_datetime = data.get('last_seen_datetime', '').strip() or None
    contact_info = data.get('contact_info', '').strip() or None
    description = data.get('description', '').strip() or None

    # Validate date format if provided
    if last_seen_date:
        try:
            datetime.strptime(last_seen_date, '%Y-%m-%d')
        except ValueError:
            return jsonify({'error': 'Invalid date format. Use YYYY-MM-DD'}), 400

    # Process photo if provided
    photo_path = None
    photo_file_path = None
    if photo and photo.filename:
        photo_path, photo_file_path, embeddings = process_uploaded_photo(photo, name)
        if photo_path is None:
            return jsonify({'error': 'Photo processing failed'}), 400
    else:
        embeddings = []

    # Create missing person record
    with db_transaction() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO missing_persons
            (name, age, gender, last_seen_location, last_seen_date, last_seen_datetime,
             contact_info, description, photo_path, registered_by, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        ''', (name, age, gender, last_seen_location, last_seen_date, last_seen_datetime,
              contact_info, description, photo_path, session['user_id']))
        person_id = cursor.lastrowid

        # Store embeddings
        for emb_data in embeddings:
            store_embedding(person_id, emb_data['embedding'])

    return jsonify({
        'message': 'Missing person registered successfully',
        'person_id': person_id,
        'embeddings_count': len(embeddings)
    }), 201


@registration_bp.route('/persons', methods=['GET'])
@login_required
def list_missing_persons():
    """List all missing persons with pagination and filters."""
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', Config.ITEMS_PER_PAGE, type=int)
    search = request.args.get('search', '').strip()
    gender = request.args.get('gender', '').strip()
    status = request.args.get('status', '').strip()

    offset = (page - 1) * per_page

    with get_db_connection() as conn:
        cursor = conn.cursor()

        # Build query with filters
        where_clauses = []
        params = []

        if search:
            where_clauses.append('(name LIKE ? OR description LIKE ?)')
            params.extend([f'%{search}%', f'%{search}%'])

        if gender:
            where_clauses.append('gender = ?')
            params.append(gender)

        if status:
            where_clauses.append('status = ?')
            params.append(status)

        where_sql = 'WHERE ' + ' AND '.join(where_clauses) if where_clauses else ''

        # Get total count
        cursor.execute(f'SELECT COUNT(*) as count FROM missing_persons {where_sql}', params)
        total = cursor.fetchone()['count']

        # Get paginated results
        params.extend([per_page, offset])
        cursor.execute(f'''
            SELECT mp.*, u.username as registered_by_name
            FROM missing_persons mp
            LEFT JOIN users u ON mp.registered_by = u.id
            {where_sql}
            ORDER BY mp.created_at DESC
            LIMIT ? OFFSET ?
        ''', params)
        persons = cursor.fetchall()

    return jsonify({
        'persons': [dict(p) for p in persons],
        'total': total,
        'page': page,
        'per_page': per_page,
        'total_pages': (total + per_page - 1) // per_page
    })


@registration_bp.route('/persons/<int:person_id>', methods=['GET'])
@login_required
def get_missing_person(person_id):
    """Get a specific missing person by ID."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT mp.*, u.username as registered_by_name
            FROM missing_persons mp
            LEFT JOIN users u ON mp.registered_by = u.id
            WHERE mp.id = ?
        ''', (person_id,))
        person = cursor.fetchone()

    if not person:
        return jsonify({'error': 'Missing person not found'}), 404

    # Get embeddings count and data
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT COUNT(*) as count FROM facial_embeddings WHERE missing_person_id = ?', (person_id,))
        embeddings_count = cursor.fetchone()['count']
        
        cursor.execute('SELECT id, image_path, created_at FROM facial_embeddings WHERE missing_person_id = ? ORDER BY created_at DESC', (person_id,))
        embeddings = cursor.fetchall()

    result = dict(person)
    result['embeddings_count'] = embeddings_count
    result['embeddings'] = [dict(e) for e in embeddings]
    return jsonify(result)


@registration_bp.route('/persons/<int:person_id>', methods=['PUT'])
@login_required
def update_missing_person(person_id):
    """Update a missing person record."""
    # Handle multipart form data
    if request.content_type and 'multipart/form-data' in request.content_type:
        data = request.form.to_dict()
        photo = request.files.get('photo')
    else:
        data = request.get_json() or {}
        photo = None

    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM missing_persons WHERE id = ?', (person_id,))
        person = cursor.fetchone()

    if not person:
        return jsonify({'error': 'Missing person not found'}), 404

    # Build update query
    update_fields = []
    params = []

    if 'name' in data:
        name = data['name'].strip()
        if not name:
            return jsonify({'error': 'Name cannot be empty'}), 400
        update_fields.append('name = ?')
        params.append(name)

    if 'age' in data:
        try:
            age = int(data['age']) if data['age'] else None
        except (ValueError, TypeError):
            age = None
        update_fields.append('age = ?')
        params.append(age)

    for field in ['gender', 'last_seen_location', 'last_seen_date', 'last_seen_datetime', 'contact_info', 'description', 'status']:
        if field in data:
            value = data[field].strip() or None
            if field in ['last_seen_date', 'last_seen_datetime'] and value:
                try:
                    if field == 'last_seen_date':
                        datetime.strptime(value, '%Y-%m-%d')
                    else:
                        datetime.strptime(value, '%Y-%m-%d %H:%M:%S')
                except ValueError:
                    return jsonify({'error': f'Invalid date format for {field}. Use YYYY-MM-DD or YYYY-MM-DD HH:MM:SS'}), 400
            update_fields.append(f'{field} = ?')
            params.append(value)

    if photo and photo.filename:
        photo_path, _, _ = process_uploaded_photo(photo, name if 'name' in data else person['name'])
        if photo_path:
            update_fields.append('photo_path = ?')
            params.append(photo_path)

    if not update_fields:
        return jsonify({'error': 'No fields to update'}), 400

    update_fields.append('updated_at = CURRENT_TIMESTAMP')
    params.append(person_id)

    with db_transaction() as conn:
        cursor = conn.cursor()
        cursor.execute(f'UPDATE missing_persons SET {", ".join(update_fields)} WHERE id = ?', params)

    return jsonify({'message': 'Missing person updated successfully'})


@registration_bp.route('/persons/<int:person_id>', methods=['DELETE'])
@login_required
def delete_missing_person(person_id):
    """Delete a missing person record (soft delete)."""
    with db_transaction() as conn:
        cursor = conn.cursor()
        cursor.execute('UPDATE missing_persons SET status = ? WHERE id = ?', ('archived', person_id))
        if cursor.rowcount == 0:
            return jsonify({'error': 'Missing person not found'}), 404

    return jsonify({'message': 'Missing person archived successfully'})


@registration_bp.route('/persons/<int:person_id>/embeddings', methods=['GET'])
@login_required
def get_person_embeddings(person_id):
    """Get all facial embeddings for a missing person."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT * FROM facial_embeddings WHERE missing_person_id = ? ORDER BY created_at DESC', (person_id,))
        embeddings = cursor.fetchall()

    return jsonify({'embeddings': [dict(e) for e in embeddings]})


# === Web Routes ===

@persons_bp.route('/', methods=['GET'])
@login_required
def list_persons():
    """Missing persons list page."""
    return render_template('persons/list.html')


@persons_bp.route('/new', methods=['GET'])
@login_required
def new_person():
    """New person registration page."""
    return render_template('persons/form.html')


@persons_bp.route('/<int:person_id>', methods=['GET'])
@login_required
def person_detail(person_id):
    """Person detail page."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            SELECT mp.*, u.username AS registered_by_name,
                   (SELECT COUNT(*) FROM facial_embeddings fe
                    WHERE fe.missing_person_id = mp.id) AS embeddings_count
            FROM missing_persons mp
            LEFT JOIN users u ON u.id = mp.registered_by
            WHERE mp.id = ?
        ''', (person_id,))
        person = cursor.fetchone()

    if not person:
        abort(404)

    return render_template('persons/detail.html', person=dict(person))


@persons_bp.route('/<int:person_id>/edit', methods=['GET'])
@login_required
def edit_person(person_id):
    """Edit person page."""
    return render_template('persons/form.html', person_id=person_id, edit_mode=True)


@persons_bp.route('/<int:person_id>/report', methods=['GET'])
@login_required
def person_report(person_id):
    """Generate PDF report for a specific case."""
    from modules.reports import ReportService
    service = ReportService()
    report = service.generate_missing_person_report(person_id)
    if not report:
        return jsonify({'error': 'Missing person not found'}), 404
    return jsonify(report)


@persons_bp.route('/new', methods=['POST'])
@login_required
def create_person():
    """Create missing person from web form."""
    # Handle file upload
    photo = request.files.get('photo')

    data = {
        'name': request.form.get('name', '').strip(),
        'age': request.form.get('age', '').strip() or None,
        'gender': request.form.get('gender', '').strip() or None,
        'last_seen_location': request.form.get('last_seen_location', '').strip() or None,
        'last_seen_date': request.form.get('last_seen_date', '').strip() or None,
        'last_seen_datetime': request.form.get('last_seen_datetime', '').strip() or None,
        'contact_info': request.form.get('contact_info', '').strip() or None,
        'description': request.form.get('description', '').strip() or None,
        'status': request.form.get('status', 'active')
    }

    # Validate
    if not data['name']:
        flash('Name is required', 'error')
        return redirect(url_for('persons.new_person'))

    try:
        age = int(data['age']) if data['age'] else None
    except ValueError:
        age = None
    data['age'] = age

    # Process photo
    if photo and photo.filename:
        data['photo'] = photo
    else:
        data['photo'] = None

    # Call API function
    session['user_id'] = session.get('user_id')  # Ensure user_id in session

    result_data = {
        'name': data['name'],
        'age': age,
        'gender': data['gender'],
        'last_seen_location': data['last_seen_location'],
        'last_seen_date': data['last_seen_date'],
        'last_seen_datetime': data['last_seen_datetime'],
        'contact_info': data['contact_info'],
        'description': data['description'],
    }

    with db_transaction() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO missing_persons
            (name, age, gender, last_seen_location, last_seen_date, last_seen_datetime,
             contact_info, description, photo_path, registered_by, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        ''', (result_data['name'], result_data['age'], result_data['gender'],
              result_data['last_seen_location'], result_data['last_seen_date'],
              result_data['last_seen_datetime'], result_data['contact_info'],
              result_data['description'], None, session['user_id']))
        person_id = cursor.lastrowid

        # Process photo
        if data['photo'] and data['photo'].filename:
            photo_path, _, embeddings = process_uploaded_photo(data['photo'], data['name'])
            if photo_path:
                # Update photo path
                cursor.execute('UPDATE missing_persons SET photo_path = ? WHERE id = ?', (photo_path, person_id))
                # Store embeddings
                for emb_data in embeddings:
                    store_embedding(person_id, emb_data['embedding'])

    flash(f'Missing person registered successfully (ID: {person_id})', 'success')
    return redirect(url_for('persons.person_detail', person_id=person_id))


if __name__ == '__main__':
    print("Registration module loaded")
