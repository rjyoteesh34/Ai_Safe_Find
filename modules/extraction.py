"""
Facial Feature Extraction Module for SAFE FIND system.
Uses FaceNet (via facenet-pytorch) to generate facial embeddings from detected faces.
"""

import cv2
import numpy as np
import torch
from facenet_pytorch import InceptionResnetV1, MTCNN
from config import Config
import os


class FaceExtractor:
    """FaceNet-based facial embedding extractor."""

    def __init__(self, model_path=None, device=None):
        self.device = device or ('cuda' if torch.cuda.is_available() else 'cpu')
        self.model = None
        self.mtcnn = None
        self.input_size = Config.INPUT_IMAGE_SIZE
        self._load_model()

    def _load_model(self):
        """Load FaceNet model (InceptionResnetV1 pretrained on VGGFace2)."""
        try:
            self.model = InceptionResnetV1(pretrained='vggface2').eval().to(self.device)
            # MTCNN for additional face alignment if needed
            self.mtcnn = MTCNN(
                image_size=self.input_size[0],
                margin=20,
                min_face_size=20,
                thresholds=[0.6, 0.7, 0.7],
                factor=0.709,
                post_process=True,
                device=self.device
            )
            print(f"FaceNet model loaded on {self.device}")
        except Exception as e:
            print(f"Error loading FaceNet model: {e}")
            self.model = None
            self.mtcnn = None

    def preprocess_face(self, face_image):
        """
        Preprocess a face image for FaceNet.

        Args:
            face_image: numpy array (BGR from OpenCV) or path to image

        Returns:
            Preprocessed tensor ready for FaceNet (1, 3, 160, 160)
        """
        if isinstance(face_image, str):
            face_image = cv2.imread(face_image)
            if face_image is None:
                return None

        # Convert BGR to RGB
        face_rgb = cv2.cvtColor(face_image, cv2.COLOR_BGR2RGB)

        # Resize to input size
        face_resized = cv2.resize(face_rgb, self.input_size)

        # Normalize to [-1, 1] as expected by FaceNet
        face_normalized = (face_resized.astype(np.float32) - 127.5) / 128.0

        # Convert to tensor (C, H, W)
        face_tensor = torch.from_numpy(face_normalized).permute(2, 0, 1).unsqueeze(0)

        return face_tensor.to(self.device)

    def extract_embedding(self, face_image):
        """
        Extract facial embedding from a face image.

        Args:
            face_image: numpy array (BGR) or path to image file

        Returns:
            numpy array of shape (512,) - the facial embedding, or None if failed
        """
        if self.model is None:
            return None

        try:
            tensor = self.preprocess_face(face_image)
            if tensor is None:
                return None

            with torch.no_grad():
                embedding = self.model(tensor)

            # Convert to numpy and normalize
            embedding_np = embedding.cpu().numpy().flatten()
            # L2 normalize
            embedding_np = embedding_np / np.linalg.norm(embedding_np)

            return embedding_np.astype(np.float32)

        except Exception as e:
            print(f"Error extracting embedding: {e}")
            return None

    def extract_embeddings_batch(self, face_images):
        """
        Extract embeddings from multiple face images.

        Args:
            face_images: List of numpy arrays or paths

        Returns:
            List of embeddings (numpy arrays) or None for failed extractions
        """
        embeddings = []
        for face in face_images:
            emb = self.extract_embedding(face)
            embeddings.append(emb)
        return embeddings


def get_embedding(image_path):
    """Standalone function to get embedding from an image file."""
    extractor = FaceExtractor()
    return extractor.extract_embedding(image_path)


def get_embedding_from_array(face_array):
    """Standalone function to get embedding from a numpy array."""
    extractor = FaceExtractor()
    return extractor.extract_embedding(face_array)


if __name__ == '__main__':
    # Test extraction
    import sys
    if len(sys.argv) > 1:
        embedding = get_embedding(sys.argv[1])
        if embedding is not None:
            print(f"Embedding shape: {embedding.shape}")
            print(f"Embedding norm: {np.linalg.norm(embedding):.4f}")
            print(f"First 10 values: {embedding[:10]}")
        else:
            print("Failed to extract embedding")