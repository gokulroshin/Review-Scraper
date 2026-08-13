import logging
from typing import Dict, List, Optional

from models import Source
from scrapers.base import BaseScraper
from scrapers.playstore import PlayStoreScraper
from scrapers.appstore import AppStoreScraper
from scrapers.reddit import RedditScraper

logger = logging.getLogger("scrapers.registry")


class ScraperRegistry:
    """Registry pattern managing discovery and retrieval of review scrapers."""

    def __init__(self):
        self._scrapers: Dict[str, BaseScraper] = {}

    def register(self, scraper: BaseScraper) -> None:
        """Register a scraper instance."""
        key = scraper.source_name.value if isinstance(scraper.source_name, Source) else str(scraper.source_name)
        self._scrapers[key] = scraper
        logger.debug("Registered scraper for source: %s", key)

    def get(self, source_name: str) -> Optional[BaseScraper]:
        """Retrieve scraper by source name."""
        return self._scrapers.get(source_name.lower())

    def get_all(self) -> List[BaseScraper]:
        """Return list of all registered scrapers."""
        return list(self._scrapers.values())

    def get_available(self) -> List[BaseScraper]:
        """Return list of scrapers that are configured and available."""
        return [s for s in self._scrapers.values() if s.is_available()]


# Default global registry instance auto-populated with standard scrapers
default_registry = ScraperRegistry()
default_registry.register(PlayStoreScraper())
default_registry.register(AppStoreScraper())
default_registry.register(RedditScraper())
