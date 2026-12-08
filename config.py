"""
Configuration module for SAFE FIND system.
Contains all configurable parameters including thresholds, paths, and model settings.
"""

import os

class Config:
    # Flask configuration
    SECRET_KEY = os.environ.get('SECRET_KEY', 'safe-find-dev-key-change-in-production')
    DEBUG = os.environ.get('DEBUG', 'True').lower() == 'true'
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    SESSION_COOKIE_SECURE = False

    # Database configuration
    DATABASE_PATH = os.environ.get('DATABASE_PATH', 'safe_find.db')

    # Model paths
    YOLO_MODEL_PATH = os.environ.get('YOLO_MODEL_PATH', 'yolov8n-face.pt')
    FACENET_MODEL_PATH = os.environ.get('FACENET_MODEL_PATH', None)  # Uses pretrained

    # Face detection settings
    DETECTION_CONFIDENCE_THRESHOLD = float(os.environ.get('DETECTION_CONFIDENCE', '0.5'))
    NMS_IOU_THRESHOLD = float(os.environ.get('NMS_IOU', '0.4'))

    # Face recognition settings
    RECOGNITION_THRESHOLD = float(os.environ.get('RECOGNITION_THRESHOLD', '0.6'))
    EMBEDDING_DIMENSION = 512  # FaceNet embedding size

    # Image processing
    INPUT_IMAGE_SIZE = (160, 160)  # FaceNet input size
    MAX_IMAGE_DIMENSION = 1920

    # Webcam settings
    WEBCAM_INDEX = int(os.environ.get('WEBCAM_INDEX', '0'))
    WEBCAM_FPS = int(os.environ.get('WEBCAM_FPS', '30'))

    # File upload
    UPLOAD_FOLDER = os.environ.get('UPLOAD_FOLDER', 'static/uploads')
    ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'mp4', 'avi', 'mov'}
    MAX_CONTENT_LENGTH = 50 * 1024 * 1024  # 50MB

    # Alert settings
    ALERT_COOLDOWN_SECONDS = int(os.environ.get('ALERT_COOLDOWN', '300'))  # 5 minutes

    # Pagination
    ITEMS_PER_PAGE = 20


class DevelopmentConfig(Config):
    DEBUG = True


class ProductionConfig(Config):
    SECRET_KEY = os.environ.get('SECRET_KEY')
    DEBUG = False
    SESSION_COOKIE_SECURE = True


config = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
    'default': DevelopmentConfig
}