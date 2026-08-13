import os
import logging
from typing import List, Dict, Any, Optional

import chromadb
from chromadb.config import Settings

from models import ProcessedReview
from storage.db import slugify_product_name

logger = logging.getLogger("rag.vectorstore")


class ChromaVectorStore:
    """Persistent ChromaDB vector store wrapper for storing and querying review embeddings."""

    def __init__(self, persist_dir: str = "./data/chroma"):
        self.persist_dir = persist_dir
        os.makedirs(os.path.abspath(persist_dir), exist_ok=True)
        self.client = chromadb.PersistentClient(path=self.persist_dir)
        logger.info("ChromaDB vector store initialized at %s", self.persist_dir)

    def _sanitize_collection_name(self, name: str) -> str:
        """Sanitize collection name to comply with ChromaDB naming rules."""
        slug = slugify_product_name(name)
        coll_name = f"reviews_{slug}"
        if len(coll_name) > 63:
            coll_name = coll_name[:63].rstrip('-_')
        return coll_name

    def get_or_create_collection(self, name: str):
        """Get or create collection with cosine similarity space."""
        coll_name = self._sanitize_collection_name(name)
        return self.client.get_or_create_collection(
            name=coll_name,
            metadata={"hnsw:space": "cosine"}
        )

    def add_reviews(
        self,
        product_name: str,
        reviews: List[ProcessedReview],
        embeddings: Optional[List[List[float]]] = None
    ) -> int:
        """
        Add review texts, metadata, and pre-computed embeddings to ChromaDB collection.
        Returns count of reviews added.
        """
        if not reviews:
            return 0

        collection = self.get_or_create_collection(product_name)

        documents = []
        metadatas = []
        ids = []
        valid_embeddings = []

        for idx, r in enumerate(reviews):
            review_id = r.id or f"rev_{idx}"
            text = r.text if hasattr(r, "text") else r.get("text", "")
            if not text:
                continue

            documents.append(text)
            ids.append(review_id)
            
            src = r.source.value if hasattr(r.source, "value") else str(r.source)
            rating_val = r.rating if hasattr(r, "rating") and r.rating is not None else -1
            date_val = r.date.isoformat() if hasattr(r, "date") and r.date else ""
            username_val = r.username if hasattr(r, "username") and r.username else ""

            metadatas.append({
                "source": src,
                "rating": int(rating_val),
                "date": date_val,
                "username": username_val,
                "review_id": review_id
            })

            if embeddings and idx < len(embeddings):
                valid_embeddings.append(embeddings[idx])

        if not documents:
            return 0

        kwargs: Dict[str, Any] = {
            "documents": documents,
            "metadatas": metadatas,
            "ids": ids
        }
        if valid_embeddings and len(valid_embeddings) == len(documents):
            kwargs["embeddings"] = valid_embeddings

        collection.add(**kwargs)
        logger.info("Added %d reviews to ChromaDB collection for '%s'", len(documents), product_name)
        return len(documents)

    def query(
        self,
        product_name: str,
        query_embedding: Optional[List[float]] = None,
        query_text: Optional[str] = None,
        n_results: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Query vector store for top-k similar review documents.
        Returns list of dict items containing text, similarity score (0.0 to 1.0), and metadata.
        """
        collection = self.get_or_create_collection(product_name)
        count = collection.count()

        if count == 0:
            return []

        limit = min(n_results, count)

        kwargs: Dict[str, Any] = {"n_results": limit}
        if query_embedding:
            kwargs["query_embeddings"] = [query_embedding]
        elif query_text:
            kwargs["query_texts"] = [query_text]
        else:
            return []

        results = collection.query(**kwargs)

        extracted = []
        if results and "documents" in results and results["documents"]:
            docs = results["documents"][0]
            distances = results.get("distances", [[]])[0]
            metas = results.get("metadatas", [[]])[0]
            res_ids = results.get("ids", [[]])[0]

            for i, doc in enumerate(docs):
                dist = distances[i] if i < len(distances) else 1.0
                # Cosine distance to similarity conversion: similarity = 1.0 - distance
                score = round(max(0.0, min(1.0, 1.0 - float(dist))), 4)
                meta = metas[i] if i < len(metas) else {}
                r_id = res_ids[i] if i < len(res_ids) else ""

                extracted.append({
                    "text": doc,
                    "score": score,
                    "metadata": meta,
                    "id": r_id
                })

        # Sort by highest similarity score
        extracted.sort(key=lambda x: x["score"], reverse=True)
        return extracted

    def delete_collection(self, product_name: str) -> bool:
        """Delete ChromaDB collection for a product."""
        coll_name = self._sanitize_collection_name(product_name)
        try:
            self.client.delete_collection(name=coll_name)
            logger.info("Deleted ChromaDB collection '%s'", coll_name)
            return True
        except Exception as e:
            logger.debug("Delete collection failed or not found: %s", e)
            return False

    def count(self, product_name: str) -> int:
        """Count total document embeddings in product collection."""
        try:
            coll = self.get_or_create_collection(product_name)
            return coll.count()
        except Exception:
            return 0
