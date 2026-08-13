import unittest
from unittest.mock import MagicMock
from datetime import date

from models import Source, Sentiment, ProcessedReview, ThemeItem
from processing.sentiment import score_sentiment, enrich_reviews_with_sentiment
from processing.insights import compute_statistics, InsightGenerator


class TestInsights(unittest.TestCase):

    def test_sentiment_scoring(self):
        s_pos, score_pos = score_sentiment("I love this application! It works amazingly well.")
        self.assertEqual(s_pos, Sentiment.POSITIVE)
        self.assertGreater(score_pos, 0.1)

        s_neg, score_neg = score_sentiment("Terrible experience. Constant crashes and total data loss!")
        self.assertEqual(s_neg, Sentiment.NEGATIVE)
        self.assertLess(score_neg, -0.1)

        s_neu, score_neu = score_sentiment("The application updated yesterday to version 2.0.")
        self.assertEqual(s_neu, Sentiment.NEUTRAL)

    def test_compute_statistics(self):
        reviews = [
            ProcessedReview(id="1", source=Source.PLAYSTORE, text="Great", original_text="Great", rating=5, date=date(2026, 1, 15), sentiment=Sentiment.POSITIVE),
            ProcessedReview(id="2", source=Source.PLAYSTORE, text="Bad", original_text="Bad", rating=1, date=date(2026, 1, 20), sentiment=Sentiment.NEGATIVE),
            ProcessedReview(id="3", source=Source.APPSTORE, text="Okay", original_text="Okay", rating=3, date=date(2026, 2, 10), sentiment=Sentiment.NEUTRAL),
            ProcessedReview(id="4", source=Source.REDDIT, text="Post", original_text="Post", rating=None, date=date(2026, 2, 15), sentiment=Sentiment.POSITIVE)
        ]

        stats = compute_statistics(reviews)
        self.assertEqual(stats["total_reviews"], 4)
        self.assertEqual(stats["source_counts"]["playstore"], 2)
        self.assertEqual(stats["source_counts"]["appstore"], 1)
        self.assertEqual(stats["source_counts"]["reddit"], 1)
        
        # Avg rating for rated (5, 1, 3 -> avg 3.0)
        self.assertEqual(stats["average_rating"], 3.0)
        self.assertEqual(stats["rating_distribution"][5], 1)
        self.assertEqual(stats["rating_distribution"][1], 1)
        self.assertEqual(stats["rating_distribution"][3], 1)
        
        # Volume over time
        self.assertEqual(len(stats["volume_over_time"]), 2)

    def test_insight_generator_with_mock_llm(self):
        mock_llm = MagicMock()
        mock_llm.is_available.return_value = True
        
        # Mock MAP response
        mock_llm.chat_json.side_effect = [
            # MAP Call 1
            {
                "pain_points": [{"theme": "Crashes on startup", "frequency": 5, "severity": 5, "quote": "App closes instantly"}],
                "pros": [{"theme": "Fast sync", "frequency": 10, "intensity": 5, "quote": "Instant sync"}]
            },
            # REDUCE Call
            {
                "pain_points": [{"rank": 1, "theme": "Crashes on startup", "frequency": 5, "severity": 5, "representative_quote": "App closes instantly"}],
                "pros": [{"rank": 1, "theme": "Fast sync", "frequency": 10, "severity": 5, "representative_quote": "Instant sync"}]
            }
        ]

        reviews = [
            ProcessedReview(id=f"rev_{i}", source=Source.PLAYSTORE, text=f"Review text {i}", original_text=f"Review text {i}", rating=4)
            for i in range(20)
        ]

        generator = InsightGenerator(llm_client=mock_llm)
        insights = generator.generate("WhatsApp", reviews)

        self.assertEqual(insights.product_name, "WhatsApp")
        self.assertEqual(insights.total_reviews, 20)
        self.assertEqual(len(insights.pain_points), 1)
        self.assertEqual(insights.pain_points[0].theme, "Crashes on startup")
        self.assertEqual(len(insights.pros), 1)
        self.assertEqual(insights.pros[0].theme, "Fast sync")


if __name__ == "__main__":
    unittest.main()
