import unittest
from datetime import date
import plotly.graph_objects as go

from models import Source, Sentiment, ProcessedReview, ProcessedInsights
from ui.charts import (
    create_rating_distribution_chart,
    create_volume_trend_chart,
    create_source_breakdown_chart,
    create_sentiment_comparison_chart
)


class TestUICharts(unittest.TestCase):

    def setUp(self):
        self.sample_reviews = [
            ProcessedReview(id="1", source=Source.PLAYSTORE, text="Good", original_text="Good", rating=5, date=date(2026, 1, 15)),
            ProcessedReview(id="2", source=Source.APPSTORE, text="Fine", original_text="Fine", rating=4, date=date(2026, 1, 20)),
            ProcessedReview(id="3", source=Source.REDDIT, text="Okay", original_text="Okay", rating=3, date=date(2026, 2, 10))
        ]
        self.sample_rating_dist = {1: 5, 2: 10, 3: 15, 4: 30, 5: 40}
        self.sample_source_counts = {"playstore": 50, "appstore": 30, "reddit": 20}
        self.sample_sentiment_by_source = {
            "playstore": {"positive": 30, "neutral": 10, "negative": 10},
            "appstore": {"positive": 20, "neutral": 5, "negative": 5},
            "reddit": {"positive": 10, "neutral": 5, "negative": 5}
        }

    def test_rating_distribution_chart(self):
        fig = create_rating_distribution_chart(self.sample_rating_dist)
        self.assertIsInstance(fig, go.Figure)
        self.assertEqual(len(fig.data), 1)
        self.assertEqual(fig.data[0].type, "bar")

    def test_volume_trend_chart(self):
        fig = create_volume_trend_chart(self.sample_reviews)
        self.assertIsInstance(fig, go.Figure)
        self.assertEqual(len(fig.data), 3) # 3 traces for Play Store, App Store, Reddit

    def test_source_breakdown_chart(self):
        fig = create_source_breakdown_chart(self.sample_source_counts)
        self.assertIsInstance(fig, go.Figure)
        self.assertEqual(len(fig.data), 1)
        self.assertEqual(fig.data[0].type, "pie")

    def test_sentiment_comparison_chart(self):
        fig = create_sentiment_comparison_chart(self.sample_sentiment_by_source)
        self.assertIsInstance(fig, go.Figure)
        self.assertEqual(len(fig.data), 3) # 3 traces for Positive, Neutral, Negative


if __name__ == "__main__":
    unittest.main()
