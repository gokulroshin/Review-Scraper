from abc import ABC, abstractmethod
from datetime import date
from typing import List, Optional, Any, Callable
from tenacity import retry, stop_after_attempt, wait_exponential

from models import Source, AppCandidate, RawReview


class BaseScraper(ABC):
    """Abstract Base Class for all review scraper modules."""

    @property
    @abstractmethod
    def source_name(self) -> Source:
        """Return the Source enum for this scraper."""
        pass

    @abstractmethod
    def search(self, product_name: str) -> List[AppCandidate]:
        """
        Search for app candidates matching the product name.
        Returns a list of AppCandidate items.
        """
        pass

    @abstractmethod
    def scrape_reviews(
        self,
        app_id: str,
        count: int = 500,
        since: Optional[date] = None
    ) -> List[RawReview]:
        """
        Scrape reviews for a specific app candidate or keyword.
        Returns a list of RawReview items.
        """
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """Return True if required API keys/dependencies exist, else False."""
        pass

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, max=10),
        reraise=True
    )
    def _request_with_retry(self, func: Callable, *args, **kwargs) -> Any:
        """Shared helper method to execute a network call with exponential backoff retries."""
        return func(*args, **kwargs)
