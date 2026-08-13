import logging
from typing import List, Optional

from models import ProcessedReview
from rag.embedder import ReviewEmbedder
from rag.vectorstore import ChromaVectorStore
from rag.qa import QAEngine

logger = logging.getLogger("rag")


def index_reviews(product_name: str, reviews: List[ProcessedReview]) -> int:
    """Helper function to index product reviews into vector store."""
    qa = QAEngine()
    return qa.index_product_reviews(product_name, reviews)
