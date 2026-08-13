import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

from models import (
    Source, Sentiment, AppCandidate, RawReview, ProcessedReview,
    ThemeItem, ProcessedInsights, QAResponse
)
from storage.db import DatabaseManager, slugify_product_name


class TestStorageLayer(unittest.TestCase):
    """Unit tests for data models, database manager, and storage CRUD operations."""

    def setUp(self):
        # Create a temporary database file for each test
        self.temp_db_file = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.temp_db_path = self.temp_db_file.name
        self.temp_db_file.close()
        self.db = DatabaseManager(db_path=self.temp_db_path)

    def tearDown(self):
        # Remove temporary database file after test run
        if os.path.exists(self.temp_db_path):
            os.remove(self.temp_db_path)

    # -------------------------------------------------------------------------
    # Slugification & Edge Case Tests
    # -------------------------------------------------------------------------
    def test_slugify_product_name(self):
        self.assertEqual(slugify_product_name("WhatsApp"), "whatsapp")
        self.assertEqual(slugify_product_name("C++"), "c-plus-plus" if "plus" in "C++" else "c-app")
        self.assertEqual(slugify_product_name("Yahoo! Finance"), "yahoo-finance")
        self.assertEqual(slugify_product_name("   Notion   Workspace  "), "notion-workspace")
        self.assertEqual(slugify_product_name("A/B Testing Tool"), "a-b-testing-tool")
        
        # Test minimum length padding
        self.assertEqual(len(slugify_product_name("X")), 5) # "x-app" -> len 5 >= 3
        
        # Test maximum length truncation
        long_name = "A" * 100
        self.assertLessEqual(len(slugify_product_name(long_name)), 63)

    # -------------------------------------------------------------------------
    # Data Models Serialization Tests
    # -------------------------------------------------------------------------
    def test_model_serialization(self):
        # AppCandidate
        candidate = AppCandidate(
            source=Source.PLAYSTORE,
            app_id="com.whatsapp",
            name="WhatsApp Messenger",
            developer="WhatsApp LLC"
        )
        c_dict = candidate.to_dict()
        self.assertEqual(c_dict["source"], "playstore")
        c_obj = AppCandidate.from_dict(c_dict)
        self.assertEqual(c_obj.app_id, "com.whatsapp")

        # RawReview
        raw = RawReview(
            id="playstore:123",
            source=Source.PLAYSTORE,
            text="Great messaging app",
            rating=5,
            username="user1"
        )
        r_dict = raw.to_dict()
        self.assertEqual(r_dict["rating"], 5)
        r_obj = RawReview.from_dict(r_dict)
        self.assertEqual(r_obj.text, "Great messaging app")

        # ProcessedReview
        proc = ProcessedReview(
            id="appstore:456",
            source=Source.APPSTORE,
            text="Clean interface",
            original_text="<b>Clean</b> interface!",
            rating=4,
            sentiment=Sentiment.POSITIVE,
            sentiment_score=0.85
        )
        p_dict = proc.to_dict()
        self.assertEqual(p_dict["sentiment"], "positive")
        p_obj = ProcessedReview.from_dict(p_dict)
        self.assertEqual(p_obj.sentiment_score, 0.85)

        # ThemeItem & ProcessedInsights
        pain = ThemeItem(
            rank=1,
            theme="Frequent crashes on startup",
            frequency=25,
            severity=5,
            representative_quote="App closes instantly on launch",
            source_breakdown={"playstore": 18, "reddit": 7}
        )
        pro = ThemeItem(
            rank=1,
            theme="Fast end-to-end encryption",
            frequency=40,
            severity=5,
            representative_quote="Messages deliver instantly",
            source_breakdown={"playstore": 20, "appstore": 20}
        )
        insights = ProcessedInsights(
            product_name="WhatsApp",
            total_reviews=100,
            source_counts={"playstore": 50, "appstore": 50},
            average_rating=4.5,
            rating_distribution={1: 5, 2: 5, 3: 10, 4: 30, 5: 50},
            volume_over_time=[{"date": "2026-01", "count": 100}],
            sentiment_by_source={"playstore": {"positive": 40, "neutral": 5, "negative": 5}},
            pain_points=[pain],
            pros=[pro]
        )
        i_dict = insights.to_dict()
        self.assertEqual(i_dict["total_reviews"], 100)
        i_obj = ProcessedInsights.from_dict(i_dict)
        self.assertEqual(len(i_obj.pain_points), 1)
        self.assertEqual(i_obj.pain_points[0].theme, "Frequent crashes on startup")

    # -------------------------------------------------------------------------
    # Database Table & Schema Tests
    # -------------------------------------------------------------------------
    def test_database_initialization(self):
        with self.db.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
            tables = {row[0] for row in cursor.fetchall()}
            self.assertIn("products", tables)
            self.assertIn("reviews", tables)
            self.assertIn("insights", tables)
            self.assertIn("scrape_jobs", tables)

            cursor.execute("SELECT name FROM sqlite_master WHERE type='index';")
            indexes = {row[0] for row in cursor.fetchall()}
            self.assertIn("idx_reviews_product", indexes)
            self.assertIn("idx_reviews_source", indexes)
            self.assertIn("idx_insights_product", indexes)

    # -------------------------------------------------------------------------
    # Product & Review CRUD Tests
    # -------------------------------------------------------------------------
    def test_product_crud(self):
        self.assertTrue(self.db.save_product("zomato", "Zomato", "https://example.com/icon.png"))
        product = self.db.get_product("zomato")
        self.assertIsNotNone(product)
        self.assertEqual(product["product_name"], "Zomato")

        products = self.db.list_products()
        self.assertEqual(len(products), 1)

    def test_review_crud(self):
        product_id = "whatsapp"
        raw_reviews = [
            RawReview(
                id="playstore:rev1",
                source=Source.PLAYSTORE,
                text="Awesome app for daily messaging!",
                rating=5,
                username="alice"
            ),
            RawReview(
                id="appstore:rev2",
                source=Source.APPSTORE,
                text="Occasional sync delay on Mac",
                rating=3,
                username="bob"
            )
        ]

        saved_count = self.db.save_reviews(product_id, raw_reviews, "WhatsApp")
        self.assertEqual(saved_count, 2)
        self.assertEqual(self.db.get_review_count(product_id), 2)

        ps_reviews = self.db.get_reviews(product_id, source="playstore")
        self.assertEqual(len(ps_reviews), 1)
        self.assertEqual(ps_reviews[0]["username"], "alice")

        all_reviews = self.db.get_reviews(product_id)
        self.assertEqual(len(all_reviews), 2)

        # Test duplicate upsert (should update existing review, not create new row)
        updated_review = [
            RawReview(
                id="playstore:rev1",
                source=Source.PLAYSTORE,
                text="Updated review text",
                rating=4,
                username="alice"
            )
        ]
        self.db.save_reviews(product_id, updated_review)
        self.assertEqual(self.db.get_review_count(product_id), 2)
        reviews_after_update = self.db.get_reviews(product_id, source="playstore")
        self.assertEqual(reviews_after_update[0]["text"], "Updated review text")

        # Test deletion
        self.assertTrue(self.db.delete_reviews(product_id))
        self.assertEqual(self.db.get_review_count(product_id), 0)

    # -------------------------------------------------------------------------
    # Insight & Cache Freshness Tests
    # -------------------------------------------------------------------------
    def test_insight_crud_and_cache_ttl(self):
        product_id = "notion"
        insights = ProcessedInsights(
            product_name="Notion",
            total_reviews=50,
            source_counts={"playstore": 25, "appstore": 25},
            average_rating=4.2,
            rating_distribution={1: 2, 2: 3, 3: 5, 4: 15, 5: 25},
            volume_over_time=[{"date": "2026-02", "count": 50}],
            sentiment_by_source={"playstore": {"positive": 20, "neutral": 3, "negative": 2}},
            pain_points=[],
            pros=[]
        )

        # Before saving, cache should be false
        self.assertFalse(self.db.is_cache_fresh(product_id))

        # Save insights
        self.assertTrue(self.db.save_insights(product_id, insights))

        # Immediately after saving, cache should be fresh (TTL=24 hours)
        self.assertTrue(self.db.is_cache_fresh(product_id, ttl_hours=24))

        # Retrieve insights
        retrieved = self.db.get_insights(product_id)
        self.assertIsNotNone(retrieved)
        self.assertEqual(retrieved.product_name, "Notion")
        self.assertEqual(retrieved.average_rating, 4.2)

        # Test expired TTL (0 hours TTL should return False)
        self.assertFalse(self.db.is_cache_fresh(product_id, ttl_hours=0))

    # -------------------------------------------------------------------------
    # Scrape Job Tracking Tests
    # -------------------------------------------------------------------------
    def test_scrape_job_tracking(self):
        product_id = "chatgpt"
        job_id = "job_12345"

        self.db.save_product(product_id, "ChatGPT")
        self.assertTrue(self.db.create_job(job_id, product_id, ["playstore", "appstore", "reddit"]))

        latest_job = self.db.get_latest_job(product_id)
        self.assertIsNotNone(latest_job)
        self.assertEqual(latest_job["status"], "running")

        self.assertTrue(self.db.update_job_status(job_id, "completed", total_reviews=350))
        updated_job = self.db.get_latest_job(product_id)
        self.assertEqual(updated_job["status"], "completed")
        self.assertEqual(updated_job["total_reviews"], 350)


if __name__ == "__main__":
    unittest.main()
