"""
Face Detection Module for SAFE FIND system.
Uses YOLOv8 for face detection in images, videos, and webcam streams.
"""

import cv2
import numpy as np
from ultralytics import YOLO
from config import Config
import os


class FaceDetector:
    """YOLOv8-based face detector."""

    def __init__(self, model_path=None, confidence_threshold=None, iou_threshold=None):
        self.model_path = model_path or Config.YOLO_MODEL_PATH
        self.confidence_threshold = confidence_threshold or Config.DETECTION_CONFIDENCE_THRESHOLD
        self.iou_threshold = iou_threshold or Config.NMS_IOU_THRESHOLD
        self.model = None
        self._load_model()

    def _load_model(self):
        """Load YOLOv8 model."""
        try:
            self.model = YOLO(self.model_path)
        except Exception as e:
            print(f"Warning: Could not load YOLO model from {self.model_path}: {e}")
            # Try to download the face detection model
            try:
                self.model = YOLO('yolov8n-face.pt')
            except Exception as e2:
                print(f"Error loading YOLO model: {e2}")
                self.model = None

    def detect(self, image):
        """
        Detect faces in an image.

        Args:
            image: numpy array (BGR format from OpenCV) or path to image file

        Returns:
            List of detections: [{'bbox': [x1, y1, x2, y2], 'confidence': float, 'class': 'face'}]
        """
        if self.model is None:
            return []

        if isinstance(image, str):
            image = cv2.imread(image)
            if image is None:
                return []

        # Run inference
        results = self.model(image, conf=self.confidence_threshold, iou=self.iou_threshold, verbose=False)

        detections = []
        for result in results:
            boxes = result.boxes
            if boxes is not None:
                for box in boxes:
                    x1, y1, x2, y2 = box.xyxy[0].cpu().numpy().astype(int)
                    conf = float(box.conf[0].cpu().numpy())
                    cls = int(box.cls[0].cpu().numpy())
                    detections.append({
                        'bbox': [x1, y1, x2, y2],
                        'confidence': conf,
                        'class_id': cls,
                        'class_name': 'face'
                    })

        return detections

    def detect_and_crop(self, image, padding=0.2):
        """
        Detect faces and return cropped face images.

        Args:
            image: numpy array or path to image
            padding: float, padding around face as fraction of face size

        Returns:
            List of tuples: (cropped_face, bbox, confidence)
        """
        detections = self.detect(image)
        crops = []

        if isinstance(image, str):
            image = cv2.imread(image)
            if image is None:
                return []

        h, w = image.shape[:2]

        for det in detections:
            x1, y1, x2, y2 = det['bbox']
            face_w = x2 - x1
            face_h = y2 - y1

            # Add padding
            pad_x = int(face_w * padding)
            pad_y = int(face_h * padding)

            x1 = max(0, x1 - pad_x)
            y1 = max(0, y1 - pad_y)
            x2 = min(w, x2 + pad_x)
            y2 = min(h, y2 + pad_y)

            cropped = image[y1:y2, x1:x2]
            if cropped.size > 0:
                crops.append((cropped, det['bbox'], det['confidence']))

        return crops


def detect_faces(image_path):
    """Standalone function to detect faces in an image file."""
    detector = FaceDetector()
    return detector.detect(image_path)


def detect_faces_from_frame(frame):
    """Standalone function to detect faces in a video frame."""
    detector = FaceDetector()
    return detector.detect(frame)


if __name__ == '__main__':
    # Test detection
    import sys
    if len(sys.argv) > 1:
        detections = detect_faces(sys.argv[1])
        print(f"Found {len(detections)} faces:")
        for d in detections:
            print(f"  {d}")