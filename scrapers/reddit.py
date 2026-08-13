import logging
from datetime import date, datetime, timezone
from typing import List, Optional

import praw

from config import load_config
from models import Source, AppCandidate, RawReview
from scrapers.base import BaseScraper

logger = logging.getLogger("scrapers.reddit")


class RedditScraper(BaseScraper):
    """Scraper implementation for Reddit discussions using PRAW."""

    def __init__(self):
        self.config = load_config()
        self._reddit: Optional[praw.Reddit] = None

    @property
    def source_name(self) -> Source:
        return Source.REDDIT

    def is_available(self) -> bool:
        """Return True if Reddit OAuth API credentials are provided in configuration."""
        return bool(
            self.config.reddit_client_id and 
            self.config.reddit_client_secret
        )

    def _get_client(self) -> Optional[praw.Reddit]:
        """Lazy initialization of PRAW Reddit client."""
        if not self.is_available():
            return None
        if self._reddit is None:
            self._reddit = praw.Reddit(
                client_id=self.config.reddit_client_id,
                client_secret=self.config.reddit_client_secret,
                user_agent=self.config.reddit_user_agent or "review-scraper/1.0"
            )
        return self._reddit

    def search(self, product_name: str) -> List[AppCandidate]:
        """Search Reddit subreddits / discussions for matching product query."""
        if not product_name.strip() or not self.is_available():
            return []

        return [
            AppCandidate(
                source=Source.REDDIT,
                app_id=product_name,
                name=f"Reddit discussions for '{product_name}'",
                description=f"Posts and comments across r/all matching {product_name}"
            )
        ]

    def scrape_reviews(
        self,
        app_id: str,
        count: int = 200,
        since: Optional[date] = None
    ) -> List[RawReview]:
        """
        Fetch relevant Reddit posts and top-level comments matching the product query.
        Applies relevance filtering: score >= 3 upvotes AND text length >= 50 chars.
        """
        client = self._get_client()
        if not client or not app_id:
            logger.warning("Reddit scraper unavailable or empty query.")
            return []

        query = app_id
        raw_reviews = []

        try:
            # Search submissions across r/all
            search_results = self._request_with_retry(
                lambda: list(client.subreddit("all").search(query, sort="relevance", limit=50))
            )

            for submission in search_results:
                # 1. Process submission selftext
                text_content = f"{submission.title}\n{submission.selftext}".strip()
                
                if (submission.score >= 3 and 
                    len(text_content) >= 50 and 
                    query.lower() in text_content.lower()):
                    
                    sub_date = datetime.fromtimestamp(submission.created_utc, tz=timezone.utc).date()
                    if not (since and sub_date < since):
                        author = str(submission.author) if submission.author else "[deleted]"
                        raw_reviews.append(
                            RawReview(
                                id=f"reddit:{submission.id}",
                                source=Source.REDDIT,
                                text=text_content,
                                rating=None,
                                date=sub_date,
                                username=author,
                                thumbs_up=submission.score,
                                subreddit=str(submission.subreddit.display_name),
                                permalink=f"https://reddit.com{submission.permalink}"
                            )
                        )

                # 2. Process top-level comments
                try:
                    submission.comments.replace_more(limit=0)
                    for comment in submission.comments:
                        c_body = getattr(comment, "body", "")
                        if not c_body:
                            continue

                        if (comment.score >= 3 and 
                            len(c_body) >= 50 and 
                            query.lower() in c_body.lower()):
                            
                            c_date = datetime.fromtimestamp(comment.created_utc, tz=timezone.utc).date()
                            if since and c_date < since:
                                continue

                            c_author = str(comment.author) if comment.author else "[deleted]"
                            raw_reviews.append(
                                RawReview(
                                    id=f"reddit:{comment.id}",
                                    source=Source.REDDIT,
                                    text=c_body,
                                    rating=None,
                                    date=c_date,
                                    username=c_author,
                                    thumbs_up=comment.score,
                                    subreddit=str(submission.subreddit.display_name),
                                    permalink=f"https://reddit.com{comment.permalink}"
                                )
                            )
                            if len(raw_reviews) >= count:
                                break
                except Exception as ce:
                    logger.debug("Error processing comments for submission %s: %s", submission.id, ce)

                if len(raw_reviews) >= count:
                    break

            logger.info("Reddit scraped %d relevant reviews for query '%s'", len(raw_reviews), query)
            return raw_reviews[:count]
        except Exception as e:
            logger.error("Reddit review scrape failed for query '%s': %s", query, e)
            return []
