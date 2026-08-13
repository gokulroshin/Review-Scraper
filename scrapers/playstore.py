import logging
from datetime import date, datetime
from typing import List, Optional

from google_play_scraper import search as gplay_search, reviews as gplay_reviews, Sort

from models import Source, AppCandidate, RawReview
from scrapers.base import BaseScraper

logger = logging.getLogger("scrapers.playstore")


class PlayStoreScraper(BaseScraper):
    """Scraper implementation for Google Play Store reviews using google-play-scraper."""

    @property
    def source_name(self) -> Source:
        return Source.PLAYSTORE

    def is_available(self) -> bool:
        """Play Store scraper relies on public endpoints; always available."""
        return True

    def search(self, product_name: str) -> List[AppCandidate]:
        """Search Google Play Store for apps matching product_name."""
        if not product_name.strip():
            return []

        try:
            results = self._request_with_retry(
                gplay_search,
                product_name,
                n_hits=5,
                lang="en",
                country="us"
            )
            candidates = []
            for item in results:
                app_id = item.get("appId")
                if not app_id:
                    continue
                candidates.append(
                    AppCandidate(
                        source=Source.PLAYSTORE,
                        app_id=app_id,
                        name=item.get("title", app_id),
                        icon_url=item.get("icon"),
                        description=item.get("description"),
                        developer=item.get("developer")
                    )
                )
            return candidates
        except Exception as e:
            logger.error("Play Store search failed for '%s': %s", product_name, e)
            return []

    def scrape_reviews(
        self,
        app_id: str,
        count: int = 500,
        since: Optional[date] = None
    ) -> List[RawReview]:
        """Fetch reviews for a given Google Play app ID."""
        if not app_id:
            return []

        try:
            result_reviews, _ = self._request_with_retry(
                gplay_reviews,
                app_id,
                count=count,
                sort=Sort.NEWEST,
                lang="en",
                country="us"
            )
            
            raw_reviews = []
            for item in result_reviews:
                review_id = item.get("reviewId")
                content = item.get("content", "")
                if not content or not review_id:
                    continue

                review_date = item.get("at")
                if isinstance(review_date, datetime):
                    review_date = review_date.date()

                if since and review_date and review_date < since:
                    continue

                version = item.get("reviewCreatedVersion") or item.get("appVersion")

                raw_reviews.append(
                    RawReview(
                        id=f"playstore:{review_id}",
                        source=Source.PLAYSTORE,
                        text=content,
                        rating=item.get("score"),
                        date=review_date,
                        username=item.get("userName"),
                        app_version=str(version) if version else None,
                        thumbs_up=item.get("thumbsUpCount")
                    )
                )

            logger.info("Play Store scraped %d reviews for app '%s'", len(raw_reviews), app_id)
            return raw_reviews
        except Exception as e:
            logger.error("Play Store review scrape failed for '%s': %s", app_id, e)
            return []
