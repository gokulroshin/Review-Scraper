import logging
from typing import List, Tuple
from textblob import TextBlob

from models import Sentiment, ProcessedReview

logger = logging.getLogger("processing.sentiment")


def score_sentiment(text: str) -> Tuple[Sentiment, float]:
    """
    Calculate text sentiment polarity using TextBlob.
    Returns (Sentiment enum, float score between -1.0 and +1.0).
    """
    if not text or not isinstance(text, str):
        return Sentiment.NEUTRAL, 0.0

    try:
        blob = TextBlob(text)
        polarity = round(float(blob.sentiment.polarity), 4)

        if polarity >= 0.1:
            sentiment = Sentiment.POSITIVE
        elif polarity <= -0.1:
            sentiment = Sentiment.NEGATIVE
        else:
            sentiment = Sentiment.NEUTRAL

        return sentiment, polarity
    except Exception as e:
        logger.debug("Sentiment scoring failed for text snippet: %s", e)
        return Sentiment.NEUTRAL, 0.0


def enrich_reviews_with_sentiment(reviews: List[ProcessedReview]) -> List[ProcessedReview]:
    """Enrich a list of ProcessedReview objects with sentiment polarity and score."""
    for r in reviews:
        sentiment, score = score_sentiment(r.text)
        r.sentiment = sentiment
        r.sentiment_score = score
    logger.info("Enriched %d reviews with sentiment scores.", len(reviews))
    return reviews
