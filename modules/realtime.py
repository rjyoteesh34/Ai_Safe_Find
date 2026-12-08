"""
Real-Time Detection Module for SAFE FIND system.
Processes live webcam feed for continuous face detection and matching.
"""

import os
import cv2
import numpy as np
import threading
import time
import json
from datetime import datetime
from flask import Blueprint, request, jsonify, render_template, Response, session
from modules.detection import FaceDetector
from modules.extraction import FaceExtractor
from modules.matching import FaceMatcher, store_embedding
from modules.alerts import generate_alert
from models.database import db_transaction, get_db_connection
from config import Config
from modules.auth import login_required
from werkzeug.utils import secure_filename

# API Blueprint
realtime_bp_api = Blueprint('realtime_api', __name__, url_prefix='/api/realtime')

# Web Blueprint
detection_bp = Blueprint('detection', __name__, url_prefix='/detection')


class RealtimeDetector:
    """Real-time webcam face detection and matching."""

    def __init__(self, camera_index=None, fps=None):
        self.camera_index = camera_index or Config.WEBCAM_INDEX
        self.target_fps = fps or Config.WEBCAM_FPS
        self.frame_interval = 1.0 / self.target_fps

        self.detector = FaceDetector()
        self.extractor = FaceExtractor()
        self.matcher = FaceMatcher()

        self.cap = None
        self.running = False
        self.thread = None
        self.latest_frame = None
        self.latest_detections = []
        self.lock = threading.Lock()

        # Results storage
        self.results = []

        # Callbacks
        self.on_detection = None
        self.on_match = None
        self.on_alert = None

    def start(self):
        """Start the real-time detection."""
        if self.running:
            return

        self.cap = cv2.VideoCapture(self.camera_index)
        if not self.cap.isOpened():
            raise RuntimeError(f"Could not open camera index {self.camera_index}")

        # Set camera properties
        self.cap.set(cv2.CAP_PROP_FPS, self.target_fps)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

        self.running = True
        self.thread = threading.Thread(target=self._detection_loop, daemon=True)
        self.thread.start()

    def stop(self):
        """Stop the real-time detection."""
        self.running = False
        if self.thread:
            self.thread.join(timeout=2.0)
        if self.cap:
            self.cap.release()
            self.cap = None

    def _detection_loop(self):
        """Main detection loop running in background thread."""
        last_time = time.time()

        while self.running:
            current_time = time.time()
            elapsed = current_time - last_time

            # Control frame rate
            if elapsed < self.frame_interval:
                time.sleep(self.frame_interval - elapsed)
                continue

            last_time = time.time()

            ret, frame = self.cap.read()
            if not ret:
                continue

            # Detect faces
            detections = self.detector.detect(frame)

            # Process each detection
            matches = []
            for det in detections:
                x1, y1, x2, y2 = det['bbox']
                face_crop = frame[y1:y2, x1:x2]

                if face_crop.size == 0:
                    continue

                # Extract embedding
                embedding = self.extractor.extract_embedding(face_crop)
                if embedding is None:
                    continue

                # Match against database
                match_results = self.matcher.match_embedding(embedding, top_k=1)

                if match_results:
                    best_match = match_results[0]
                    det['match'] = best_match
                    matches.append((det, best_match))

                    # Generate alert for high-confidence matches
                    if best_match['similarity'] >= self.matcher.threshold:
                        self._handle_match(frame, det, best_match)

            # Update latest results thread-safely
            with self.lock:
                self.latest_frame = frame.copy()
                self.latest_detections = detections

            # Call callbacks
            if self.on_detection:
                self.on_detection(detections)

            for det, match in matches:
                if self.on_match:
                    self.on_match(det, match)

    def _handle_match(self, frame, detection, match):
        """Handle a positive match - generate alert and log detection."""
        try:
            # Save detection record
            with db_transaction() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT INTO detection_records
                    (source_type, source_path, detected_faces, matched_person_id,
                     similarity_score, confidence_score, detection_data, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ''', (
                    'webcam',
                    f'camera_{self.camera_index}',
                    1,
                    match['person_id'],
                    match['similarity'],
                    detection['confidence'],
                    json.dumps({'bbox': detection['bbox']})
                ))
                detection_record_id = cursor.lastrowid

            # Generate alert
            alert_id = generate_alert(
                detection_record_id=detection_record_id,
                missing_person_id=match['person_id'],
                similarity_score=match['similarity'],
                message=f"Potential match found: {match['person_name']} "
                       f"(similarity: {match['similarity']:.2%})"
            )

            if self.on_alert:
                self.on_alert(alert_id, match, detection)

        except Exception as e:
            print(f"Error handling match: {e}")

    def get_latest_frame(self):
        """Get the latest processed frame (thread-safe)."""
        with self.lock:
            if self.latest_frame is not None:
                return self.latest_frame.copy()
        return None

    def get_latest_detections(self):
        """Get the latest detections (thread-safe)."""
        with self.lock:
            return self.latest_detections.copy()

    def process_frame(self, frame):
        """Process a single frame (for testing or non-realtime use)."""
        detections = self.detector.detect(frame)
        results = []

        for det in detections:
            x1, y1, x2, y2 = det['bbox']
            face_crop = frame[y1:y2, x1:x2]

            if face_crop.size == 0:
                continue

            embedding = self.extractor.extract_embedding(face_crop)
            if embedding is None:
                continue

            matches = self.matcher.match_embedding(embedding, top_k=1)
            if matches:
                det['match'] = matches[0]

            results.append(det)

        return results


# Global instance for Flask routes
_realtime_detector = None


def get_realtime_detector():
    """Get or create the global realtime detector instance."""
    global _realtime_detector
    if _realtime_detector is None:
        _realtime_detector = RealtimeDetector()
    return _realtime_detector


def start_realtime_detection():
    """Start realtime detection."""
    detector = get_realtime_detector()
    detector.start()


def stop_realtime_detection():
    """Stop realtime detection."""
    global _realtime_detector
    if _realtime_detector:
        _realtime_detector.stop()


# ==== API Routes ====

@realtime_bp_api.route('/start', methods=['POST'])
@login_required
def api_start_detection():
    """Start realtime detection."""
    global _realtime_detector
    try:
        if _realtime_detector is None:
            _realtime_detector = RealtimeDetector()
        _realtime_detector.start()
        return jsonify({'message': 'Real-time detection started'})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@realtime_bp_api.route('/stop', methods=['POST'])
@login_required
def api_stop_detection():
    """Stop realtime detection."""
    global _realtime_detector
    if _realtime_detector:
        _realtime_detector.stop()
    return jsonify({'message': 'Real-time detection stopped'})


@realtime_bp_api.route('/process-image', methods=['POST'])
@login_required
def api_process_image():
    """Process an uploaded image."""
    if 'image' not in request.files:
        return jsonify({'error': 'No image provided'}), 400

    file = request.files['image']
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400

    # Validate file type
    if not allowed_file(file.filename):
        return jsonify({'error': 'Invalid file type'}), 400

    # Save file temporarily
    filename = secure_filename(file.filename)
    upload_dir = os.path.join(Config.UPLOAD_FOLDER, 'uploads')
    os.makedirs(upload_dir, exist_ok=True)
    filepath = os.path.join(upload_dir, f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{filename}")
    file.save(filepath)

    # Process image
    from modules.detection import FaceDetector
    from modules.extraction import FaceExtractor
    from modules.matching import FaceMatcher
    import base64

    detector = FaceDetector()
    extractor = FaceExtractor()
    matcher = FaceMatcher()
    if detector.model is None:
        os.remove(filepath)
        return jsonify({'error': 'Face detection model is unavailable. Configure YOLO_MODEL_PATH with a valid face model.'}), 503

    # Detect faces
    detections = detector.detect(filepath)
    image = cv2.imread(filepath)

    results = {
        'detections': [],
        'matches': [],
        'annotated_image': None
    }

    for det in detections:
        x1, y1, x2, y2 = det['bbox']
        face_crop = image[y1:y2, x1:x2] if image is not None else None

        if face_crop is None or face_crop.size == 0:
            continue

        # Extract embedding
        embedding = extractor.extract_embedding(face_crop)
        if embedding is None:
            continue

        # Match
        match_results = matcher.match_embedding(embedding, top_k=1)
        det['embedding'] = embedding.tolist() if embedding is not None else None

        if match_results:
            det['match'] = match_results[0]
            results['matches'].append(det)

        results['detections'].append(det)

    # Create annotated image
    if image is not None:
        from utils.image_processing import draw_detections
        annotated = draw_detections(image, results['detections'])
        _, buffer = cv2.imencode('.jpg', annotated)
        results['annotated_image'] = base64.b64encode(buffer.tobytes()).decode()
        results['annotated_image_format'] = 'data:image/jpeg;base64,' + results['annotated_image']

    # Clean up temp file
    try:
        os.remove(filepath)
    except:
        pass

    return jsonify(results)


def allowed_file(filename):
    """Check if file extension is allowed."""
    if '.' not in filename:
        return False
    ext = filename.rsplit('.', 1)[1].lower()
    return ext in ['png', 'jpg', 'jpeg', 'gif', 'bmp']


@realtime_bp_api.route('/process-video', methods=['POST'])
@login_required
def api_process_video():
    """Process an uploaded video file."""
    if 'video' not in request.files:
        return jsonify({'error': 'No video provided'}), 400

    file = request.files['video']
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400

    # Validate file type
    ext = file.filename.rsplit('.', 1)[1].lower() if '.' in file.filename else ''
    if ext not in ['mp4', 'avi', 'mov', 'mkv']:
        return jsonify({'error': 'Invalid video file type'}), 400

    # Save file temporarily
    filename = secure_filename(file.filename)
    upload_dir = os.path.join(Config.UPLOAD_FOLDER, 'uploads')
    os.makedirs(upload_dir, exist_ok=True)
    filepath = os.path.join(upload_dir, f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{filename}")
    file.save(filepath)

    # Process video (extract frames at intervals)
    detector = FaceDetector()
    extractor = FaceExtractor()
    matcher = FaceMatcher()
    if detector.model is None:
        os.remove(filepath)
        return jsonify({'error': 'Face detection model is unavailable. Configure YOLO_MODEL_PATH with a valid face model.'}), 503

    cap = cv2.VideoCapture(filepath)
    frame_count = 0
    results = {
        'total_frames': 0,
        'detections': [],
        'matches': []
    }

    while cap.isOpened():
        ret, frame = cap.read()
        if not ret:
            break

        frame_count += 1
        if frame_count % 30 != 0:  # Process every 30th frame
            continue

        results['total_frames'] = frame_count

        # Detect faces
        detections = detector.detect(frame)

        for det in detections:
            x1, y1, x2, y2 = det['bbox']
            face_crop = frame[y1:y2, x1:x2]

            if face_crop.size == 0:
                continue

            # Extract embedding
            embedding = extractor.extract_embedding(face_crop)
            if embedding is None:
                continue

            # Match
            match_results = matcher.match_embedding(embedding, top_k=1)
            if match_results:
                det['match'] = match_results[0]
                results['matches'].append(det)

            results['detections'].append(det)

    cap.release()

    # Clean up
    try:
        os.remove(filepath)
    except:
        pass

    return jsonify(results)


# ==== Web Routes ====

@detection_bp.route('/', methods=['GET'])
@login_required
def detection_index():
    """Detection page with webcam, image upload, video upload options."""
    model_available = any(
        os.path.isfile(path)
        for path in {Config.YOLO_MODEL_PATH, 'yolov8n-face.pt'}
    )
    return render_template(
        'detection/index.html',
        face_model_available=model_available,
    )


@detection_bp.route('/webcam')
@login_required
def webcam_feed():
    """MJPEG stream for webcam feed."""
    from modules.detection import FaceDetector
    from utils.image_processing import draw_detections
    import base64

    try:
        cap = cv2.VideoCapture(0)
        detector = FaceDetector()
    except Exception as e:
        return jsonify({'error': str(e)}), 500

    def generate():
        while True:
            ret, frame = cap.read()
            if not ret:
                break

            detections = detector.detect(frame)
            annotated = draw_detections(frame, detections)

            _, buffer = cv2.imencode('.jpg', annotated)
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')

    return Response(generate(), mimetype='multipart/x-mixed-replace; boundary=frame')


@detection_bp.route('/results', methods=['GET'])
@login_required
def detection_results():
    """Detection results page."""
    return render_template('detection/results.html')


if __name__ == '__main__':
    print("Realtime module loaded")


