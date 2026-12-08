"""
Image Processing Utilities for SAFE FIND system.
Helper functions for OpenCV image operations.
"""

import cv2
import numpy as np
import os
from config import Config
from PIL import Image
import io


def load_image(path):
    """
    Load an image from file path.

    Args:
        path: Path to image file

    Returns:
        numpy array (BGR format) or None if failed
    """
    if not os.path.exists(path):
        return None
    return cv2.imread(path)


def save_image(image, path):
    """
    Save an image to file.

    Args:
        image: numpy array (BGR)
        path: Output path

    Returns:
        bool: Success status
    """
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return cv2.imwrite(path, image)
    except Exception as e:
        print(f"Error saving image: {e}")
        return False


def crop_face(image, bbox):
    """
    Crop face region from image using bounding box.

    Args:
        image: numpy array (BGR)
        bbox: [x1, y1, x2, y2] coordinates

    Returns:
        Cropped face image or None if invalid
    """
    x1, y1, x2, y2 = bbox
    h, w = image.shape[:2]

    # Clamp coordinates to image bounds
    x1 = max(0, min(x1, w - 1))
    y1 = max(0, min(y1, h - 1))
    x2 = max(0, min(x2, w))
    y2 = max(0, min(y2, h))

    if x2 <= x1 or y2 <= y1:
        return None

    return image[y1:y2, x1:x2]


def resize_image(image, size):
    """
    Resize image to target size.

    Args:
        image: numpy array
        size: (width, height) tuple

    Returns:
        Resized image
    """
    return cv2.resize(image, size, interpolation=cv2.INTER_AREA)


def draw_bbox(image, bbox, label=None, confidence=None, color=(0, 255, 0), thickness=2):
    """
    Draw bounding box on image with optional label and confidence.

    Args:
        image: numpy array (BGR)
        bbox: [x1, y1, x2, y2] coordinates
        label: Optional text label
        confidence: Optional confidence score (0-1)
        color: BGR color tuple
        thickness: Line thickness

    Returns:
        Annotated image
    """
    annotated = image.copy()
    x1, y1, x2, y2 = map(int, bbox)

    # Draw rectangle
    cv2.rectangle(annotated, (x1, y1), (x2, y2), color, thickness)

    # Prepare label text
    text_parts = []
    if label:
        text_parts.append(str(label))
    if confidence is not None:
        text_parts.append(f"{confidence:.2%}")

    if text_parts:
        text = " | ".join(text_parts)
        font = cv2.FONT_HERSHEY_SIMPLEX
        font_scale = 0.6
        font_thickness = 1

        # Get text size
        (text_w, text_h), baseline = cv2.getTextSize(text, font, font_scale, font_thickness)

        # Draw text background
        cv2.rectangle(
            annotated,
            (x1, y1 - text_h - baseline - 5),
            (x1 + text_w + 5, y1),
            color,
            -1
        )

        # Draw text
        cv2.putText(
            annotated,
            text,
            (x1 + 2, y1 - baseline - 2),
            font,
            font_scale,
            (255, 255, 255),
            font_thickness
        )

    return annotated


def frame_to_jpeg(frame, quality=85):
    """
    Convert OpenCV frame to JPEG bytes for web streaming.

    Args:
        frame: numpy array (BGR)
        quality: JPEG quality (1-100)

    Returns:
        JPEG bytes or None if failed
    """
    try:
        encode_param = [int(cv2.IMWRITE_JPEG_QUALITY), quality]
        _, buffer = cv2.imencode('.jpg', frame, encode_param)
        return buffer.tobytes()
    except Exception as e:
        print(f"Error encoding frame to JPEG: {e}")
        return None


def allowed_file(filename):
    """
    Check if file extension is allowed for upload.

    Args:
        filename: Name of the file

    Returns:
        bool: True if allowed
    """
    if '.' not in filename:
        return False
    ext = filename.rsplit('.', 1)[1].lower()
    return ext in Config.ALLOWED_EXTENSIONS


def draw_detections(image, detections, color=(0, 255, 0), thickness=2):
    """
    Draw multiple detections on image.

    Args:
        image: numpy array (BGR)
        detections: List of detection dicts with 'bbox', 'confidence', optional 'match'
        color: BGR color for boxes
        thickness: Line thickness

    Returns:
        Annotated image
    """
    annotated = image.copy()

    for det in detections:
        bbox = det.get('bbox')
        confidence = det.get('confidence')
        match = det.get('match')

        if bbox is None:
            continue

        label = "Face"
        if match:
            label = f"{match.get('person_name', 'Unknown')} ({match.get('similarity', 0):.2%})"
            color = (0, 0, 255)  # Red for matches

        annotated = draw_bbox(annotated, bbox, label, confidence, color, thickness)

    return annotated


def normalize_image(image):
    """
    Normalize image pixel values to [0, 1] range.

    Args:
        image: numpy array (uint8)

    Returns:
        Normalized float32 image
    """
    return image.astype(np.float32) / 255.0


def denormalize_image(image):
    """
    Convert normalized image back to uint8.

    Args:
        image: numpy array (float32, 0-1)

    Returns:
        uint8 image
    """
    return np.clip(image * 255, 0, 255).astype(np.uint8)


def bgr_to_rgb(image):
    """Convert BGR to RGB."""
    return cv2.cvtColor(image, cv2.COLOR_BGR2RGB)


def rgb_to_bgr(image):
    """Convert RGB to BGR."""
    return cv2.cvtColor(image, cv2.COLOR_RGB2BGR)


def enhance_image(image, alpha=1.2, beta=10):
    """
    Enhance image contrast and brightness.

    Args:
        image: numpy array
        alpha: Contrast control (1.0 = no change)
        beta: Brightness control (0 = no change)

    Returns:
        Enhanced image
    """
    return cv2.convertScaleAbs(image, alpha=alpha, beta=beta)


def get_image_info(image):
    """
    Get basic info about an image.

    Args:
        image: numpy array

    Returns:
        dict with width, height, channels, dtype
    """
    if image is None:
        return None
    h, w = image.shape[:2]
    c = image.shape[2] if len(image.shape) > 2 else 1
    return {
        'width': w,
        'height': h,
        'channels': c,
        'dtype': str(image.dtype)
    }


if __name__ == '__main__':
    # Test functions
    import sys
    if len(sys.argv) > 1:
        img = load_image(sys.argv[1])
        if img is not None:
            info = get_image_info(img)
            print(f"Image info: {info}")

            # Test crop
            cropped = crop_face(img, [100, 100, 300, 300])
            if cropped is not None:
                print(f"Cropped shape: {cropped.shape}")

            # Test draw
            annotated = draw_bbox(img, [100, 100, 300, 300], "Test", 0.95)
            save_image(annotated, 'test_annotated.jpg')
            print("Saved annotated image")
        else:
            print("Failed to load image")
