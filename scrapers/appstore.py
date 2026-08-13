import logging
import urllib.parse
import urllib.request
import json
from datetime import date, datetime
from typing import List, Optional

from app_store_scraper import AppStore

from models import Source, AppCandidate, RawReview
from scrapers.base import BaseScraper

logger = logging.getLogger("scrapers.appstore")


class AppStoreScraper(BaseScraper):
    """Scraper implementation for Apple App Store reviews using app-store-scraper & iTunes API."""

    @property
    def source_name(self) -> Source:
        return Source.APPSTORE

    def is_available(self) -> bool:
        """App Store scraper relies on public endpoints; always available."""
        return True

    def search(self, product_name: str) -> List[AppCandidate]:
        """Search Apple App Store using official iTunes Search API."""
        if not product_name.strip():
            return []

        try:
            encoded_query = urllib.parse.quote(product_name)
            url = f"https://itunes.apple.com/search?term={encoded_query}&entity=software&limit=5"
            
            def _fetch_itunes():
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=10) as response:
                    return json.loads(response.read().decode("utf-8"))

            data = self._request_with_retry(_fetch_itunes)
            results = data.get("results", [])
            
            candidates = []
            for item in results:
                track_id = item.get("trackId")
                track_name = item.get("trackName")
                if not track_id or not track_name:
                    continue
                
                candidates.append(
                    AppCandidate(
                        source=Source.APPSTORE,
                        app_id=str(track_id),
                        name=track_name,
                        icon_url=item.get("artworkUrl100"),
                        description=item.get("description"),
                        developer=item.get("artistName")
                    )
                )
            return candidates
        except Exception as e:
            logger.error("App Store search failed for '%s': %s", product_name, e)
            return []

    def scrape_reviews(
        self,
        app_id: str,
        count: int = 500,
        since: Optional[date] = None
    ) -> List[RawReview]:
        """Fetch reviews for a given Apple App Store app ID or product name."""
        if not app_id:
            return []

        # If app_id is numeric ID, resolve app_name via search if possible
        app_name = app_id
        if app_id.isdigit():
            candidates = self.search(app_id)
            if not candidates:
                # Try search by general query if numeric search yielded nothing
                candidates = self.search(app_name)
            if candidates:
                app_name = candidates[0].name

        try:
            # app_store_scraper requires app_name and app_id
            app = AppStore(country="us", app_name=app_name, app_id=app_id if app_id.isdigit() else None)
            self._request_with_retry(app.review, how_many=count)
            
            raw_reviews = []
            for item in app.reviews:
                review_text = item.get("review", "")
                if not review_text:
                    continue

                r_id = item.get("id") or str(abs(hash(review_text)))
                r_date = item.get("date")
                if isinstance(r_date, datetime):
                    r_date = r_date.date()

                if since and r_date and r_date < since:
                    continue

                raw_reviews.append(
                    RawReview(
                        id=f"appstore:{r_id}",
                        source=Source.APPSTORE,
                        text=review_text,
                        rating=item.get("rating"),
                        date=r_date,
                        username=item.get("userName"),
                        app_version=item.get("version")
                    )
                )

            logger.info("App Store scraped %d reviews for app '%s'", len(raw_reviews), app_id)
            return raw_reviews
        except Exception as e:
            logger.error("App Store review scrape failed for '%s': %s", app_id, e)
            return []
