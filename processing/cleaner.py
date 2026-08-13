import re
import unicodedata
import logging
from typing import List, Optional, Union, Dict, Any
from langdetect import detect, LangDetectException

from models import Source, RawReview, ProcessedReview, Sentiment

logger = logging.getLogger("processing.cleaner")


def clean_review_text(text: str, max_chars: int = 1000) -> Optional[str]:
    """
    Apply 6-step text cleaning pipeline:
    1. Strip HTML tags
    2. Remove URLs
    3. Normalize unicode (NFC)
    4. Collapse excessive whitespace
    5. Length & noise check (minimum 10 chars, max 1,000 chars)
    6. Language detection filter (English only)
    
    Returns cleaned string, or None if review should be dropped.
    """
    if not text or not isinstance(text, str):
        return None

    # Step 1: Strip HTML tags
    cleaned = re.sub(r'<[^>]+>', ' ', text)

    # Step 2: Remove URLs
    cleaned = re.sub(r'https?://\S+|www\.\S+', ' ', cleaned)

    # Step 3: Normalize unicode
    cleaned = unicodedata.normalize('NFC', cleaned)

    # Step 4: Collapse whitespace
    cleaned = re.sub(r'\s+', ' ', cleaned).strip()

    # Step 5: Truncate & Length check
    if len(cleaned) > max_chars:
        cleaned = cleaned[:max_chars].rsplit(' ', 1)[0] + "..."

    if len(cleaned) < 10:
        return None

    # Step 6: Language detection filter (English check)
    try:
        lang = detect(cleaned)
        if lang != 'en':
            return None
    except LangDetectException:
        # Keep review if language detection fails on short/punctuation-heavy text
        pass

    return cleaned


def clean_reviews(raw_reviews: List[Union[RawReview, Dict[str, Any]]]) -> List[ProcessedReview]:
    """
    Clean a list of raw reviews and convert them into ProcessedReview items.
    Drops reviews that fail text cleaning or language filter.
    """
    processed_list: List[ProcessedReview] = []

    for r in raw_reviews:
        if isinstance(r, RawReview):
            r_dict = r.to_dict()
        elif isinstance(r, dict):
            r_dict = r
        else:
            continue

        raw_id = r_dict.get("id") or "review_unknown"
        source_val = r_dict.get("source", "playstore")
        source_enum = Source(source_val) if isinstance(source_val, str) and source_val in Source._value2member_map_ else Source.PLAYSTORE
        
        orig_text = r_dict.get("text", "")
        cleaned_text = clean_review_text(orig_text)

        if not cleaned_text:
            continue

        r_date = r_dict.get("date")
        if isinstance(r_date, str) and r_date:
            try:
                from datetime import date as dt_date
                r_date = dt_date.fromisoformat(r_date.split("T")[0])
            except ValueError:
                r_date = None

        processed_list.append(
            ProcessedReview(
                id=raw_id,
                source=source_enum,
                text=cleaned_text,
                original_text=orig_text,
                rating=r_dict.get("rating"),
                date=r_date,
                sentiment=Sentiment.NEUTRAL,
                sentiment_score=0.0,
                username=r_dict.get("username"),
                app_version=r_dict.get("app_version"),
                subreddit=r_dict.get("subreddit"),
                permalink=r_dict.get("permalink")
            )
        )

    logger.info("Cleaned %d raw reviews into %d valid ProcessedReview records.", len(raw_reviews), len(processed_list))
    return processed_list
