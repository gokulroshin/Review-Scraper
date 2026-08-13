import unittest
from datetime import datetime, date

from models import Source, Sentiment, ProcessedReview, ThemeItem, ProcessedInsights
from export import (
    export_reviews_csv,
    export_insights_csv,
    export_markdown_report,
    export_pdf_report
)


class TestExportSubsystem(unittest.TestCase):

    def setUp(self):
        self.reviews = [
            ProcessedReview(
                id="r1", source=Source.PLAYSTORE, text="App crashes on startup",
                original_text="App crashes on startup", rating=1, date=date(2026, 1, 10),
                sentiment=Sentiment.NEGATIVE, sentiment_score=-0.8, username="user1"
            ),
            ProcessedReview(
                id="r2", source=Source.APPSTORE, text="Love the smooth user interface",
                original_text="Love the smooth user interface", rating=5, date=date(2026, 1, 12),
                sentiment=Sentiment.POSITIVE, sentiment_score=0.9, username="user2"
            )
        ]
        self.insights = ProcessedInsights(
            product_name="TestApp",
            total_reviews=2,
            source_counts={"playstore": 1, "appstore": 1, "reddit": 0},
            average_rating=3.0,
            rating_distribution={1: 1, 2: 0, 3: 0, 4: 0, 5: 1},
            volume_over_time=[{"date": "2026-01", "count": 2}],
            sentiment_by_source={"playstore": {"negative": 1}, "appstore": {"positive": 1}},
            pain_points=[
                ThemeItem(rank=1, theme="Crashes on launch", frequency=1, severity=5, representative_quote="App crashes on startup")
            ],
            pros=[
                ThemeItem(rank=1, theme="Smooth interface", frequency=1, severity=5, representative_quote="Love the smooth user interface")
            ],
            generated_at=datetime.utcnow(),
            model_used="llama-3.3-70b-versatile"
        )

    def test_export_reviews_csv(self):
        csv_data = export_reviews_csv(self.reviews)
        self.assertIn("App crashes on startup", csv_data)
        self.assertIn("playstore", csv_data)
        self.assertIn("rating", csv_data)

    def test_export_insights_csv(self):
        csv_data = export_insights_csv(self.insights)
        self.assertIn("Crashes on launch", csv_data)
        self.assertIn("Smooth interface", csv_data)
        self.assertIn("Pain Point", csv_data)

    def test_export_markdown_report(self):
        md_data = export_markdown_report(self.insights)
        self.assertIn("# Executive Product Review Intelligence Report: TestApp", md_data)
        self.assertIn("Crashes on launch", md_data)
        self.assertIn("Smooth interface", md_data)

    def test_export_pdf_report(self):
        pdf_bytes = export_pdf_report(self.insights)
        self.assertIsInstance(pdf_bytes, bytes)
        self.assertGreater(len(pdf_bytes), 100)
        self.assertTrue(pdf_bytes.startswith(b"%PDF"))


if __name__ == "__main__":
    unittest.main()
