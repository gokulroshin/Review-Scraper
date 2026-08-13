import os
import shutil
import tempfile
import unittest
from unittest.mock import MagicMock
from datetime import date

from models import Source, Sentiment, ProcessedReview, QAResponse
from rag.embedder import ReviewEmbedder
from rag.vectorstore import ChromaVectorStore
from rag.qa import QAEngine


class TestRAGEngine(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()
        self.vs = ChromaVectorStore(persist_dir=self.temp_dir)
        self.embedder = ReviewEmbedder(model_name="all-MiniLM-L6-v2")

        self.sample_reviews = [
            ProcessedReview(
                id="rev_1",
                source=Source.PLAYSTORE,
                text="The application crashes frequently on Android 14 after the recent update.",
                original_text="The application crashes frequently on Android 14 after the recent update.",
                rating=1,
                date=date(2026, 1, 10),
                sentiment=Sentiment.NEGATIVE,
                sentiment_score=-0.8,
                username="alice"
            ),
            ProcessedReview(
                id="rev_2",
                source=Source.APPSTORE,
                text="Love the real-time sync feature across desktop and mobile devices!",
                original_text="Love the real-time sync feature across desktop and mobile devices!",
                rating=5,
                date=date(2026, 1, 12),
                sentiment=Sentiment.POSITIVE,
                sentiment_score=0.9,
                username="bob"
            ),
            ProcessedReview(
                id="rev_3",
                source=Source.REDDIT,
                text="Customer support is very slow and took 3 weeks to answer my billing ticket.",
                original_text="Customer support is very slow and took 3 weeks to answer my billing ticket.",
                rating=None,
                date=date(2026, 1, 15),
                sentiment=Sentiment.NEGATIVE,
                sentiment_score=-0.6,
                username="charlie"
            )
        ]

    def tearDown(self):
        if os.path.exists(self.temp_dir):
            shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_embedder_vector_output(self):
        embeddings = self.embedder.encode_batch(["Great messaging app", "Terrible crash bug"])
        self.assertEqual(len(embeddings), 2)
        self.assertEqual(len(embeddings[0]), 384)

        q_vec = self.encode_query = self.embedder.encode_query("crashes")
        self.assertEqual(len(q_vec), 384)

    def test_vectorstore_add_and_query(self):
        product_name = "TestApp"
        embeddings = self.embedder.encode_batch([r.text for r in self.sample_reviews])
        
        saved_count = self.vs.add_reviews(product_name, self.sample_reviews, embeddings=embeddings)
        self.assertEqual(saved_count, 3)

        # Query vector store for crash complaints
        query_vec = self.embedder.encode_query("crash on android")
        results = self.vs.query(product_name, query_embedding=query_vec, n_results=2)
        
        self.assertGreaterEqual(len(results), 1)
        self.assertIn("crashes", results[0]["text"].lower())
        self.assertGreater(results[0]["score"], 0.3)

    def test_qa_engine_grounded_answer(self):
        mock_llm = MagicMock()
        mock_llm.is_available.return_value = True
        mock_llm.chat.return_value = "According to a 1-star Play Store review, the app crashes frequently on Android 14."

        qa = QAEngine(vectorstore=self.vs, embedder=self.embedder, llm_client=mock_llm)
        
        # Index reviews
        qa.index_product_reviews("TestApp", self.sample_reviews)

        # Targeted question
        resp: QAResponse = qa.answer_question("TestApp", "Why does the app crash?")
        
        self.assertIn("Android 14", resp.answer)
        self.assertGreater(len(resp.sources), 0)
        self.assertGreaterEqual(resp.confidence, 0.3)

    def test_qa_engine_off_topic_rejection(self):
        mock_llm = MagicMock()
        mock_llm.is_available.return_value = True
        
        qa = QAEngine(vectorstore=self.vs, embedder=self.embedder, llm_client=mock_llm)
        qa.index_product_reviews("TestApp", self.sample_reviews)

        # Completely unrelated query
        resp: QAResponse = qa.answer_question("TestApp", "What is the capital of France?")
        
        self.assertIn("don't have enough review data", resp.answer)
        self.assertEqual(len(resp.sources), 0)
        self.assertEqual(resp.confidence, 0.0)


if __name__ == "__main__":
    unittest.main()
