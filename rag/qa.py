import logging
from typing import List, Dict, Any, Optional

from config import load_config, AppConfig
from models import ProcessedReview, QAResponse
from processing.llm_client import GroqClient
from processing.prompts.qa_answer import QA_SYSTEM_PROMPT, QA_USER_PROMPT
from rag.embedder import ReviewEmbedder
from rag.vectorstore import ChromaVectorStore

logger = logging.getLogger("rag.qa")


class QAEngine:
    """Orchestrates RAG indexing, similarity search, threshold filtering, and grounded Q&A generation."""

    def __init__(
        self,
        vectorstore: Optional[ChromaVectorStore] = None,
        embedder: Optional[ReviewEmbedder] = None,
        llm_client: Optional[GroqClient] = None,
        config: Optional[AppConfig] = None
    ):
        self.config = config or load_config()
        self.vs = vectorstore or ChromaVectorStore(persist_dir=self.config.chroma_dir)
        self.embedder = embedder or ReviewEmbedder(model_name=self.config.embedding_model)
        self.llm = llm_client or GroqClient(api_key=self.config.groq_api_key, model=self.config.groq_model)

    def index_product_reviews(self, product_name: str, reviews: List[ProcessedReview]) -> int:
        """
        Embed and persist review texts into ChromaDB vector store collection.
        Skips indexing if collection already contains vector embeddings.
        """
        if not reviews:
            return 0

        existing_count = self.vs.count(product_name)
        if existing_count >= len(reviews):
            logger.info("Collection '%s' already indexed (%d vectors).", product_name, existing_count)
            return existing_count

        texts = [r.text if hasattr(r, "text") else r.get("text", "") for r in reviews]
        logger.info("Generating embeddings for %d reviews of product '%s'...", len(texts), product_name)
        
        embeddings = self.embedder.encode_batch(texts, batch_size=self.config.embedding_batch_size)
        saved_count = self.vs.add_reviews(product_name, reviews, embeddings=embeddings)
        return saved_count

    def answer_question(
        self,
        product_name: str,
        question: str,
        reviews: Optional[List[ProcessedReview]] = None
    ) -> QAResponse:
        """
        Answer a user question grounded in review context:
        1. Auto-index reviews if not indexed yet.
        2. Vector search top-k results.
        3. Filter by similarity threshold (>= 0.3).
        4. Generate grounded LLM response with review citations.
        """
        if not question or not question.strip():
            return QAResponse(
                answer="Please enter a valid question about the product reviews.",
                sources=[],
                confidence=0.0,
                query=question or ""
            )

        # 1. Index reviews if needed
        if reviews:
            self.index_product_reviews(product_name, reviews)

        # 2. Vector search query
        query_embedding = self.embedder.encode_query(question)
        retrieved_docs = self.vs.query(
            product_name=product_name,
            query_embedding=query_embedding,
            n_results=self.config.rag_top_k
        )

        # 3. Filter by similarity threshold (minimum 0.3 similarity)
        min_threshold = self.config.rag_min_similarity
        relevant = [doc for doc in retrieved_docs if doc.get("score", 0.0) >= min_threshold]

        if not relevant:
            logger.info("No reviews met similarity threshold (min %.2f) for query '%s'", min_threshold, question)
            return QAResponse(
                answer="I don't have enough review data to answer this question.",
                sources=[],
                confidence=0.0,
                query=question
            )

        max_confidence = max(doc["score"] for doc in relevant)
        sources_meta = [
            {
                "text": doc["text"],
                "score": doc["score"],
                "source": doc["metadata"].get("source", "unknown"),
                "rating": doc["metadata"].get("rating", -1),
                "username": doc["metadata"].get("username", "")
            }
            for doc in relevant[:5]
        ]

        # 4. Generate grounded response
        if not self.llm.is_available():
            # Fallback response synthesizer
            fallback_text = f"Based on {len(relevant)} relevant reviews:\n\n"
            for idx, doc in enumerate(relevant[:3], 1):
                src = doc['metadata'].get('source', 'review').upper()
                rating = doc['metadata'].get('rating', 'N/A')
                fallback_text += f"{idx}. [{src} | ★ {rating}]: \"{doc['text']}\"\n"
            return QAResponse(
                answer=fallback_text,
                sources=sources_meta,
                confidence=max_confidence,
                query=question
            )

        # Build grounded LLM prompt
        formatted_excerpts = ""
        for idx, doc in enumerate(relevant[:7], 1):
            src = doc["metadata"].get("source", "review").upper()
            rating = doc["metadata"].get("rating")
            rating_str = f"Rating: {rating}/5" if rating and rating > 0 else "Rating: N/A"
            formatted_excerpts += f"Excerpt [{idx}] ({src}, {rating_str}): \"{doc['text']}\"\n\n"

        user_prompt = QA_USER_PROMPT.format(
            product_name=product_name,
            question=question,
            formatted_excerpts=formatted_excerpts
        )

        try:
            answer_text = self.llm.chat(
                system_prompt=QA_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                temperature=self.config.llm_temperature
            )
            return QAResponse(
                answer=answer_text,
                sources=sources_meta,
                confidence=max_confidence,
                query=question
            )
        except Exception as e:
            logger.error("RAG LLM Q&A generation failed: %s", e)
            return QAResponse(
                answer="Error generating response. Please try again.",
                sources=sources_meta,
                confidence=max_confidence,
                query=question
            )
