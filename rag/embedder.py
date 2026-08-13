import logging
from typing import List, Union
import numpy as np
from sentence_transformers import SentenceTransformer

from config import load_config

logger = logging.getLogger("rag.embedder")


class ReviewEmbedder:
    """Sentence transformer embedding model wrapper for review text vectorization."""

    def __init__(self, model_name: str = "all-MiniLM-L6-v2"):
        self.model_name = model_name
        self._model: Optional[SentenceTransformer] = None

    def _get_model(self) -> SentenceTransformer:
        """Lazy loading of SentenceTransformer model."""
        if self._model is None:
            logger.info("Loading sentence transformer model '%s'...", self.model_name)
            self._model = SentenceTransformer(self.model_name)
        return self._model

    def encode_batch(self, texts: List[str], batch_size: int = 64) -> List[List[float]]:
        """
        Encode a list of text strings into vector embeddings.
        Returns a list of 384-dimensional float vector lists.
        """
        if not texts:
            return []

        # Truncate texts to prevent OOM
        sanitized_texts = [t[:1000] if isinstance(t, str) else "" for t in texts]

        model = self._get_model()
        embeddings = model.encode(
            sanitized_texts,
            batch_size=batch_size,
            show_progress_bar=False,
            convert_to_numpy=True
        )

        if isinstance(embeddings, np.ndarray):
            return embeddings.tolist()
        return [e.tolist() if hasattr(e, "tolist") else list(e) for e in embeddings]

    def encode_query(self, query: str) -> List[float]:
        """Encode a single query string into a vector float list."""
        if not query or not query.strip():
            return [0.0] * 384

        model = self._get_model()
        embedding = model.encode([query.strip()[:500]], convert_to_numpy=True)[0]
        if hasattr(embedding, "tolist"):
            return embedding.tolist()
        return list(embedding)
