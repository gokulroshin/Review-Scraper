import unittest
from models import Source, RawReview
from processing.cleaner import clean_review_text, clean_reviews


class TestCleaner(unittest.TestCase):

    def test_strip_html(self):
        text = "<b>Great app</b> with <i>excellent</i> UI!"
        cleaned = clean_review_text(text)
        self.assertEqual(cleaned, "Great app with excellent UI!")

    def test_remove_urls(self):
        text = "Check this link http://example.com/test for info and www.test.com"
        cleaned = clean_review_text(text)
        self.assertEqual(cleaned, "Check this link for info and")

    def test_unicode_normalization(self):
        # NFD accent vs NFC accent
        text = "café feature is awesome and very reliable"
        cleaned = clean_review_text(text)
        self.assertIsNotNone(cleaned)
        self.assertIn("café", cleaned)

    def test_collapse_whitespace(self):
        text = "Too    many     spaces   here   in   text"
        cleaned = clean_review_text(text)
        self.assertEqual(cleaned, "Too many spaces here in text")

    def test_length_filter(self):
        # Short text < 10 chars should be dropped
        self.assertIsNone(clean_review_text("ok"))
        self.assertIsNone(clean_review_text("good app"))
        self.assertIsNotNone(clean_review_text("Great application with great features!"))

    def test_language_filter(self):
        # English review
        self.assertIsNotNone(clean_review_text("This app works wonderfully well for our daily tasks."))
        # Spanish review should be dropped
        self.assertIsNone(clean_review_text("Esta aplicación es muy mala y se traba a cada rato."))

    def test_clean_reviews_conversion(self):
        raw_list = [
            RawReview(id="1", source=Source.PLAYSTORE, text="Fantastic experience using this daily!"),
            RawReview(id="2", source=Source.APPSTORE, text="bad"),  # should be dropped
            RawReview(id="3", source=Source.REDDIT, text="Esta app no me gusta nada en absoluto.")  # dropped (spanish)
        ]
        processed = clean_reviews(raw_list)
        self.assertEqual(len(processed), 1)
        self.assertEqual(processed[0].id, "1")
        self.assertEqual(processed[0].text, "Fantastic experience using this daily!")


if __name__ == "__main__":
    unittest.main()
