"""
Face Matching Module for SAFE FIND system.
Compares detected facial embeddings with registered embeddings using cosine similarity.
"""

import numpy as np
from sklearn.metrics.pairwise import cosine_similarity
from models.database import get_db_connection, db_transaction
from config import Config


class FaceMatcher:
    """Cosine similarity-based face matcher."""

    def __init__(self, threshold=None):
        self.threshold = threshold or Config.RECOGNITION_THRESHOLD

    def compute_similarity(self, embedding1, embedding2):
        """
        Compute cosine similarity between two embeddings.

        Args:
            embedding1, embedding2: numpy arrays of shape (512,)

        Returns:
            float: cosine similarity score [-1, 1]
        """
        # Ensure embeddings are 2D for sklearn
        emb1 = embedding1.reshape(1, -1)
        emb2 = embedding2.reshape(1, -1)
        return float(cosine_similarity(emb1, emb2)[0, 0])

    def match_embedding(self, query_embedding, top_k=5):
        """
        Match a query embedding against all registered embeddings.

        Args:
            query_embedding: numpy array of shape (512,)
            top_k: number of top matches to return

        Returns:
            List of matches: [{'person_id', 'person_name', 'similarity', 'embedding_id'}]
        """
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT fe.id, fe.missing_person_id, fe.embedding, mp.name
                FROM facial_embeddings fe
                JOIN missing_persons mp ON fe.missing_person_id = mp.id
            ''')
            rows = cursor.fetchall()

        if not rows:
            return []

        matches = []
        for row in rows:
            try:
                # Convert blob back to numpy array
                stored_embedding = np.frombuffer(row['embedding'], dtype=np.float32)
                if stored_embedding.shape[0] != query_embedding.shape[0]:
                    continue

                similarity = self.compute_similarity(query_embedding, stored_embedding)

                if similarity >= self.threshold:
                    matches.append({
                        'embedding_id': row['id'],
                        'person_id': row['missing_person_id'],
                        'person_name': row['name'],
                        'similarity': similarity
                    })
            except Exception as e:
                print(f"Error comparing embedding {row['id']}: {e}")
                continue

        # Sort by similarity descending
        matches.sort(key=lambda x: x['similarity'], reverse=True)
        return matches[:top_k]

    def verify_match(self, query_embedding, person_id):
        """
        Verify if a query embedding matches a specific person.

        Args:
            query_embedding: numpy array of shape (512,)
            person_id: ID of the missing person to verify against

        Returns:
            dict: {'matched': bool, 'similarity': float, 'threshold': float}
        """
        with get_db_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT embedding FROM facial_embeddings WHERE missing_person_id = ?', (person_id,))
            rows = cursor.fetchall()

        if not rows:
            return {'matched': False, 'similarity': 0.0, 'threshold': self.threshold}

        max_similarity = 0.0
        for row in rows:
            try:
                stored_embedding = np.frombuffer(row['embedding'], dtype=np.float32)
                similarity = self.compute_similarity(query_embedding, stored_embedding)
                max_similarity = max(max_similarity, similarity)
            except Exception:
                continue

        return {
            'matched': max_similarity >= self.threshold,
            'similarity': max_similarity,
            'threshold': self.threshold
        }


def store_embedding(person_id, embedding, image_path=None):
    """Store a facial embedding in the database."""
    if embedding is None:
        return None

    # Ensure embedding is float32
    embedding = embedding.astype(np.float32)
    embedding_blob = embedding.tobytes()

    with db_transaction() as conn:
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO facial_embeddings (missing_person_id, embedding, image_path, created_at)
            VALUES (?, ?, ?, CURRENT_TIMESTAMP)
        ''', (person_id, embedding_blob, image_path))
        return cursor.lastrowid


def get_person_embeddings(person_id):
    """Get all embeddings for a person as numpy arrays."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute('SELECT embedding FROM facial_embeddings WHERE missing_person_id = ?', (person_id,))
        rows = cursor.fetchall()

    embeddings = []
    for row in rows:
        try:
            emb = np.frombuffer(row['embedding'], dtype=np.float32)
            embeddings.append(emb)
        except Exception:
            continue
    return embeddings


def match_face(query_embedding, threshold=None):
    """Standalone function to match a face against the database."""
    matcher = FaceMatcher(threshold)
    return matcher.match_embedding(query_embedding)


if __name__ == '__main__':
    # Test matching
    import sys
    if len(sys.argv) > 1:
        # Load embedding from file or generate test
        test_embedding = np.random.randn(512).astype(np.float32)
        test_embedding = test_embedding / np.linalg.norm(test_embedding)

        matches = match_face(test_embedding)
        print(f"Found {len(matches)} matches:")
        for m in matches:
            print(f"  Person: {m['person_name']} (ID: {m['person_id']}), Similarity: {m['similarity']:.4f}")