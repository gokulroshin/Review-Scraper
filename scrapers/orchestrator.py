import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Dict, Tuple, Optional, Any

from config import load_config, AppConfig
from models import RawReview, AppCandidate, Source
from scrapers import default_registry, ScraperRegistry
from storage.db import DatabaseManager, slugify_product_name

logger = logging.getLogger("scrapers.orchestrator")


def search_candidates_all(
    product_name: str,
    registry: Optional[ScraperRegistry] = None
) -> Dict[str, List[AppCandidate]]:
    """
    Search for app/community candidates across all registered scrapers.
    Returns a dictionary mapping source_name -> List[AppCandidate].
    """
    reg = registry or default_registry
    results: Dict[str, List[AppCandidate]] = {}

    with ThreadPoolExecutor(max_workers=3) as executor:
        future_to_source = {}
        for scraper in reg.get_all():
            if not scraper.is_available():
                continue
            src_key = scraper.source_name.value if isinstance(scraper.source_name, Source) else str(scraper.source_name)
            future = executor.submit(scraper.search, product_name)
            future_to_source[future] = src_key

        for future in as_completed(future_to_source):
            src_key = future_to_source[future]
            try:
                candidates = future.result()
                results[src_key] = candidates
            except Exception as e:
                logger.error("Search candidate failed for source '%s': %s", src_key, e)
                results[src_key] = []

    return results


def _scrape_single_source(
    scraper: Any,
    app_id: str,
    count: int
) -> List[RawReview]:
    """Helper method to run scrape_reviews for a single scraper instance."""
    return scraper.scrape_reviews(app_id=app_id, count=count)


def scrape_all(
    product_name: str,
    config: Optional[AppConfig] = None,
    registry: Optional[ScraperRegistry] = None,
    selected_apps: Optional[Dict[str, str]] = None,
    db_manager: Optional[DatabaseManager] = None
) -> Tuple[List[RawReview], List[str]]:
    """
    Orchestrate multi-source review scraping in parallel.
    Enforces failure isolation, SQLite cache persistence, and minimum viability check.
    
    Returns (all_raw_reviews, warnings_list).
    """
    cfg = config or load_config()
    reg = registry or default_registry
    db = db_manager or DatabaseManager(db_path=f"{cfg.data_dir}/{cfg.sqlite_db_name}")
    
    product_slug = slugify_product_name(product_name)
    all_reviews: List[RawReview] = []
    warnings: List[str] = []

    selected = selected_apps or {}

    # If app IDs not provided for a source, attempt search to get top candidate
    target_app_ids: Dict[str, str] = {}
    for scraper in reg.get_all():
        src_key = scraper.source_name.value if isinstance(scraper.source_name, Source) else str(scraper.source_name)
        if not scraper.is_available():
            warnings.append(f"{src_key.title()}: skipped (not configured / missing credentials)")
            continue

        if src_key in selected and selected[src_key]:
            target_app_ids[src_key] = selected[src_key]
        else:
            # Fallback search top candidate
            candidates = scraper.search(product_name)
            if candidates:
                target_app_ids[src_key] = candidates[0].app_id
            else:
                warnings.append(f"{src_key.title()}: no matching product candidate found")

    # Run available scrapers concurrently via ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=3) as executor:
        future_to_source = {}
        for scraper in reg.get_all():
            src_key = scraper.source_name.value if isinstance(scraper.source_name, Source) else str(scraper.source_name)
            if src_key not in target_app_ids:
                continue

            app_id = target_app_ids[src_key]
            future = executor.submit(_scrape_single_source, scraper, app_id, cfg.max_reviews_per_source)
            future_to_source[future] = src_key

        for future in as_completed(future_to_source):
            src_key = future_to_source[future]
            try:
                reviews = future.result()
                if not reviews:
                    warnings.append(f"{src_key.title()}: returned 0 reviews")
                else:
                    all_reviews.extend(reviews)
            except Exception as e:
                logger.exception("Scraper %s failed during execution: %s", src_key, e)
                warnings.append(f"{src_key.title()}: scraping failed ({e})")

    # Enforce minimum viability threshold
    if len(all_reviews) < 10:
        warnings.append("⚠️ Very few reviews found (<10 total). Insights may be limited.")

    # Save scraped raw reviews into SQLite DB
    if all_reviews and db:
        saved_count = db.save_reviews(product_slug, all_reviews, product_name=product_name)
        logger.info("Persisted %d raw reviews to SQLite DB for '%s' (slug: %s)", saved_count, product_name, product_slug)

    return all_reviews, warnings
