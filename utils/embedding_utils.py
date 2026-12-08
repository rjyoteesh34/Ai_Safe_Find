"""
Embedding Utilities for SAFE FIND system.
Helper functions for FaceNet embedding operations.
"""

import numpy as np
import json
import base64
from config import Config


def embedding_to_bytes(embedding):
    """Convert numpy embedding to bytes for storage."""
    if embedding is None:
        return None
    return embedding.astype(np.float32).tobytes()


def bytes_to_embedding(blob):
    """Convert bytes back to numpy embedding."""
    if blob is None:
        return None
    return np.frombuffer(blob, dtype=np.float32)


def embedding_to_base64(embedding):
    """Convert embedding to base64 string for JSON serialization."""
    if embedding is None:
        return None
    return base64.b64encode(embedding.astype(np.float32).tobytes()).decode('utf-8')


def base64_to_embedding(b64_string):
    """Convert base64 string back to numpy embedding."""
    if b64_string is None:
        return None
    return np.frombuffer(base64.b64decode(b64_string), dtype=np.float32)


def embedding_to_list(embedding):
    """Convert embedding to Python list for JSON."""
    if embedding is None:
        return None
    return embedding.astype(float).tolist()


def list_to_embedding(emb_list):
    """Convert Python list to numpy embedding."""
    if emb_list is None:
        return None
    return np.array(emb_list, dtype=np.float32)


def normalize_embedding(embedding):
    """L2 normalize an embedding."""
    if embedding is None:
        return None
    norm = np.linalg.norm(embedding)
    if norm == 0:
        return embedding
    return embedding / norm


def cosine_similarity(emb1, emb2):
    """Compute cosine similarity between two embeddings."""
    if emb1 is None or emb2 is None:
        return 0.0

    emb1 = normalize_embedding(emb1)
    emb2 = normalize_embedding(emb2)

    return float(np.dot(emb1, emb2))


def euclidean_distance(emb1, emb2):
    """Compute Euclidean distance between two embeddings."""
    if emb1 is None or emb2 is None:
        return float('inf')
    return float(np.linalg.norm(emb1 - emb2))


def average_embeddings(embeddings):
    """Compute average of multiple embeddings."""
    if not embeddings:
        return None

    valid_embeddings = [e for e in embeddings if e is not None]
    if not valid_embeddings:
        return None

    avg = np.mean(valid_embeddings, axis=0)
    return normalize_embedding(avg)


def find_best_match(query_embedding, candidate_embeddings, threshold=0.6):
    """
    Find best matching embedding from candidates.

    Args:
        query_embedding: numpy array
        candidate_embeddings: list of numpy arrays
        threshold: minimum similarity threshold

    Returns:
        dict with 'index', 'similarity', 'matched' or None if no match
    """
    best_idx = -1
    best_sim = -1.0

    for i, cand in enumerate(candidate_embeddings):
        if cand is None:
            continue
        sim = cosine_similarity(query_embedding, cand)
        if sim > best_sim:
            best_sim = sim
            best_idx = i

    if best_idx >= 0 and best_sim >= threshold:
        return {
            'index': best_idx,
            'similarity': best_sim,
            'matched': True
        }
    return {
        'index': best_idx,
        'similarity': best_sim,
        'matched': False
    }


def compute_embedding_quality(embedding):
    """
    Compute quality metrics for an embedding.

    Returns:
        dict with 'norm', 'entropy', 'quality_score'
    """
    if embedding is None:
        return {'norm': 0, 'entropy': 0, 'quality_score': 0}

    norm = float(np.linalg.norm(embedding))

    # Compute entropy-like measure (distribution of values)
    abs_emb = np.abs(embedding)
    probs = abs_emb / (np.sum(abs_emb) + 1e-10)
    entropy = float(-np.sum(probs * np.log(probs + 1e-10)))

    # Quality score: normalized norm * normalized entropy
    quality_score = min(norm, 1.0) * (entropy / np.log(len(embedding)))

    return {
        'norm': norm,
        'entropy': entropy,
        'quality_score': quality_score
    }


def augment_embedding(embedding, noise_level=0.01):
    """Add small noise to embedding for data augmentation."""
    if embedding is None:
        return None
    noise = np.random.normal(0, noise_level, embedding.shape).astype(np.float32)
    augmented = embedding + noise
    return normalize_embedding(augmented)


def batch_cosine_similarity(query_embedding, candidate_embeddings):
    """
    Compute cosine similarity between query and multiple candidates efficiently.

    Args:
        query_embedding: (512,) numpy array
        candidate_embeddings: (N, 512) numpy array

    Returns:
        (N,) numpy array of similarities
    """
    if query_embedding is None or candidate_embeddings is None:
        return np.array([])

    query_norm = normalize_embedding(query_embedding).reshape(1, -1)
    candidates_norm = np.array([normalize_embedding(e) for e in candidate_embeddings])

    return np.dot(candidates_norm, query_norm.T).flatten()


def save_embeddings_json(embeddings_dict, filepath):
    """Save embeddings dictionary to JSON file."""
    serializable = {}
    for key, emb in embeddings_dict.items():
        serializable[key] = embedding_to_list(emb)

    with open(filepath, 'w') as f:
        json.dump(serializable, f)


def load_embeddings_json(filepath):
    """Load embeddings dictionary from JSON file."""
    with open(filepath, 'r') as f:
        data = json.load(f)

    embeddings = {}
    for key, emb_list in data.items():
        embeddings[key] = list_to_embedding(emb_list)

    return embeddings


class EmbeddingCache:
    """Simple in-memory cache for embeddings."""

    def __init__(self, max_size=1000):
        self.cache = {}
        self.max_size = max_size
        self.access_order = []

    def get(self, key):
        if key in self.cache:
            self.access_order.remove(key)
            self.access_order.append(key)
            return self.cache[key]
        return None

    def set(self, key, embedding):
        if key in self.cache:
            self.access_order.remove(key)
        elif len(self.cache) >= self.max_size:
            # Remove least recently used
            oldest = self.access_order.pop(0)
            del self.cache[oldest]

        self.cache[key] = embedding
        self.access_order.append(key)

    def clear(self):
        self.cache.clear()
        self.access_order.clear()

    def __len__(self):
        return len(self.cache)


# Global embedding cache
_embedding_cache = EmbeddingCache()


def get_cached_embedding(key):
    """Get embedding from cache."""
    return _embedding_cache.get(key)


def set_cached_embedding(key, embedding):
    """Set embedding in cache."""
    _embedding_cache.set(key, embedding)


def clear_embedding_cache():
    """Clear the embedding cache."""
    _embedding_cache.clear()