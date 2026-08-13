import unittest
from unittest.mock import patch, MagicMock
from datetime import date, datetime, timezone

from models import Source, AppCandidate, RawReview
from scrapers.base import BaseScraper
from scrapers import ScraperRegistry, default_registry
from scrapers.playstore import PlayStoreScraper
from scrapers.appstore import AppStoreScraper
from scrapers.reddit import RedditScraper
from scrapers.orchestrator import scrape_all, search_candidates_all


class DummyScraper(BaseScraper):
    def __init__(self, name: Source, available: bool = True, reviews: list = None):
        self._name = name
        self._available = available
        self._reviews = reviews or []

    @property
    def source_name(self) -> Source:
        return self._name

    def is_available(self) -> bool:
        return self._available

    def search(self, product_name: str) -> list:
        return [AppCandidate(source=self._name, app_id=f"dummy_{self._name.value}", name=f"Dummy {product_name}")]

    def scrape_reviews(self, app_id: str, count: int = 500, since: date = None) -> list:
        return self._reviews


class TestScrapers(unittest.TestCase):

    def test_scraper_registry(self):
        reg = ScraperRegistry()
        dummy_ps = DummyScraper(Source.PLAYSTORE)
        dummy_rd = DummyScraper(Source.REDDIT, available=False)
        
        reg.register(dummy_ps)
        reg.register(dummy_rd)
        
        self.assertEqual(len(reg.get_all()), 2)
        self.assertEqual(len(reg.get_available()), 1)
        self.assertEqual(reg.get("playstore"), dummy_ps)

    @patch("scrapers.playstore.gplay_search")
    @patch("scrapers.playstore.gplay_reviews")
    def test_playstore_scraper(self, mock_reviews, mock_search):
        mock_search.return_value = [{
            "appId": "com.whatsapp",
            "title": "WhatsApp Messenger",
            "icon": "http://example.com/icon.png",
            "developer": "WhatsApp LLC",
            "description": "Simple. Reliable. Private."
        }]
        
        now = datetime.now()
        mock_reviews.return_value = ([{
            "reviewId": "rev_101",
            "userName": "John",
            "content": "Great messaging experience",
            "score": 5,
            "thumbsUpCount": 10,
            "reviewCreatedVersion": "2.24.1",
            "at": now
        }], None)

        scraper = PlayStoreScraper()
        candidates = scraper.search("WhatsApp")
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0].app_id, "com.whatsapp")

        reviews = scraper.scrape_reviews("com.whatsapp", count=10)
        self.assertEqual(len(reviews), 1)
        self.assertEqual(reviews[0].id, "playstore:rev_101")
        self.assertEqual(reviews[0].rating, 5)
        self.assertEqual(reviews[0].text, "Great messaging experience")

    @patch("urllib.request.urlopen")
    @patch("scrapers.appstore.AppStore")
    def test_appstore_scraper(self, mock_appstore_cls, mock_urlopen):
        # Mock iTunes Search API response
        mock_response = MagicMock()
        mock_response.read.return_value = json_bytes = b'''{
            "results": [{
                "trackId": 310633997,
                "trackName": "WhatsApp Messenger",
                "artworkUrl100": "http://example.com/ios.png",
                "artistName": "WhatsApp Inc."
            }]
        }'''
        mock_response.__enter__.return_value = mock_response
        mock_urlopen.return_value = mock_response

        # Mock AppStore review scraper
        mock_app_inst = MagicMock()
        mock_app_inst.reviews = [{
            "id": "app_rev_202",
            "userName": "Sarah",
            "review": "Smooth UI and fast delivery",
            "rating": 4,
            "version": "24.1.0",
            "date": datetime.now()
        }]
        mock_appstore_cls.return_value = mock_app_inst

        scraper = AppStoreScraper()
        candidates = scraper.search("WhatsApp")
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0].app_id, "310633997")

        reviews = scraper.scrape_reviews("310633997", count=10)
        self.assertEqual(len(reviews), 1)
        self.assertEqual(reviews[0].id, "appstore:app_rev_202")
        self.assertEqual(reviews[0].rating, 4)

    @patch("scrapers.reddit.praw.Reddit")
    def test_reddit_scraper(self, mock_praw_cls):
        mock_reddit_inst = MagicMock()
        mock_praw_cls.return_value = mock_reddit_inst

        # Mock submission search
        mock_sub = MagicMock()
        mock_sub.id = "post_1"
        mock_sub.title = "Notion review discussion"
        mock_sub.selftext = "This is a detailed post about using Notion for daily productivity and team tasks."
        mock_sub.score = 15
        mock_sub.created_utc = 1700000000
        mock_sub.author = "notion_user"
        mock_sub.subreddit.display_name = "Notion"
        mock_sub.permalink = "/r/Notion/comments/post_1/notion_review/"
        mock_sub.comments = []

        mock_subreddit = MagicMock()
        mock_subreddit.search.return_value = [mock_sub]
        mock_reddit_inst.subreddit.return_value = mock_subreddit

        with patch("scrapers.reddit.load_config") as mock_cfg:
            mock_cfg_inst = MagicMock()
            mock_cfg_inst.reddit_client_id = "fake_id"
            mock_cfg_inst.reddit_client_secret = "fake_secret"
            mock_cfg_inst.reddit_user_agent = "test/1.0"
            mock_cfg.return_value = mock_cfg_inst

            scraper = RedditScraper()
            self.assertTrue(scraper.is_available())

            reviews = scraper.scrape_reviews("Notion", count=10)
            self.assertEqual(len(reviews), 1)
            self.assertEqual(reviews[0].id, "reddit:post_1")
            self.assertEqual(reviews[0].source, Source.REDDIT)
            self.assertIn("Notion", reviews[0].text)

    def test_orchestrator(self):
        reg = ScraperRegistry()
        rev1 = RawReview(id="ps:1", source=Source.PLAYSTORE, text="Review 1 "*10, rating=5)
        rev2 = RawReview(id="as:2", source=Source.APPSTORE, text="Review 2 "*10, rating=4)

        reg.register(DummyScraper(Source.PLAYSTORE, reviews=[rev1]))
        reg.register(DummyScraper(Source.APPSTORE, reviews=[rev2]))
        reg.register(DummyScraper(Source.REDDIT, available=False))

        reviews, warnings = scrape_all("TestProduct", registry=reg)
        
        self.assertEqual(len(reviews), 2)
        # Should contain warning for missing reddit credentials & low review count (<10)
        self.assertTrue(any("Reddit" in w for w in warnings))
        self.assertTrue(any("<10" in w for w in warnings))


if __name__ == "__main__":
    unittest.main()
