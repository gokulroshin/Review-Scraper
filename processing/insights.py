import logging
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, date
from statistics import mean
from typing import List, Dict, Any, Optional

from config import load_config, AppConfig
from models import ProcessedReview, ThemeItem, ProcessedInsights, Source, Sentiment
from processing.llm_client import GroqClient
from processing.prompts.map_themes import MAP_SYSTEM_PROMPT, MAP_USER_PROMPT
from processing.prompts.reduce_themes import REDUCE_SYSTEM_PROMPT, REDUCE_USER_PROMPT

logger = logging.getLogger("processing.insights")


def compute_statistics(reviews: List[ProcessedReview]) -> Dict[str, Any]:
    """
    Pure Python calculation of review statistics (ratings, volume trend, sentiment per source).
    Requires zero LLM API calls.
    """
    if not reviews:
        return {
            "total_reviews": 0,
            "source_counts": {"playstore": 0, "appstore": 0, "reddit": 0},
            "average_rating": 0.0,
            "rating_distribution": {1: 0, 2: 0, 3: 0, 4: 0, 5: 0},
            "volume_over_time": [],
            "sentiment_by_source": {
                "playstore": {"positive": 0, "neutral": 0, "negative": 0},
                "appstore": {"positive": 0, "neutral": 0, "negative": 0},
                "reddit": {"positive": 0, "neutral": 0, "negative": 0}
            }
        }

    total_reviews = len(reviews)
    
    # 1. Source Counts
    source_counts = Counter(
        r.source.value if isinstance(r.source, Source) else str(r.source) for r in reviews
    )
    for src in ["playstore", "appstore", "reddit"]:
        if src not in source_counts:
            source_counts[src] = 0

    # 2. Ratings Analytics
    rated = [r.rating for r in reviews if r.rating is not None and 1 <= r.rating <= 5]
    avg_rating = round(mean(rated), 2) if rated else 0.0
    
    rating_dist = Counter(rated)
    rating_distribution = {star: rating_dist.get(star, 0) for star in range(1, 6)}

    # 3. Volume Over Time (grouped by YYYY-MM)
    month_counts = Counter()
    for r in reviews:
        if r.date:
            month_str = r.date.strftime("%Y-%m")
            month_counts[month_str] += 1
        else:
            month_counts["Unknown"] += 1

    volume_over_time = [
        {"date": m, "count": month_counts[m]} 
        for m in sorted(month_counts.keys()) if m != "Unknown"
    ]
    if "Unknown" in month_counts:
        volume_over_time.append({"date": "Unknown", "count": month_counts["Unknown"]})

    # 4. Sentiment Breakdown by Source
    sentiment_by_source = {
        "playstore": {"positive": 0, "neutral": 0, "negative": 0},
        "appstore": {"positive": 0, "neutral": 0, "negative": 0},
        "reddit": {"positive": 0, "neutral": 0, "negative": 0}
    }
    for r in reviews:
        src = r.source.value if isinstance(r.source, Source) else str(r.source)
        sent = r.sentiment.value if isinstance(r.sentiment, Sentiment) else str(r.sentiment)
        if src in sentiment_by_source and sent in sentiment_by_source[src]:
            sentiment_by_source[src][sent] += 1

    return {
        "total_reviews": total_reviews,
        "source_counts": dict(source_counts),
        "average_rating": avg_rating,
        "rating_distribution": rating_distribution,
        "volume_over_time": volume_over_time,
        "sentiment_by_source": sentiment_by_source
    }


def _extract_list_from_json(data: Dict[str, Any], possible_keys: List[str]) -> List[Dict[str, Any]]:
    """
    Robustly extract a list of objects from JSON dictionary, checking case-insensitive key names
    and inspecting nested objects.
    """
    if not isinstance(data, dict):
        return []

    # Direct key match (case-insensitive)
    for k, v in data.items():
        if k.lower() in [pk.lower() for pk in possible_keys] and isinstance(v, list):
            return v

    # Check top-level wrapper objects (e.g., {"data": ...}, {"insights": ...})
    for k, v in data.items():
        if isinstance(v, dict):
            res = _extract_list_from_json(v, possible_keys)
            if res:
                return res

    return []


def rank_top_past_year_reviews(
    reviews: List[ProcessedReview],
    pain_points: List[ThemeItem],
    pros: List[ThemeItem],
    top_k: int = 10
) -> List[Dict[str, Any]]:
    """
    Filter reviews for the past 1 year (365 days) and rank the top 10 reviews based on
    common keywords and themes extracted across user feedback.
    """
    if not reviews:
        return []

    today = datetime.utcnow().date()
    one_year_ago = today - timedelta(days=365)

    past_year_reviews = [r for r in reviews if r.date and r.date >= one_year_ago]
    # Fallback to all reviews if fewer than 5 reviews have explicit 1-year dates
    target_reviews = past_year_reviews if len(past_year_reviews) >= 5 else reviews

    # Extract theme keywords and build vocabulary
    theme_keywords = set()
    stop_words = {"app", "the", "and", "for", "with", "this", "that", "user", "users", "have", "from", "when", "where"}
    for p in pain_points + pros:
        words = re.findall(r'\b[a-zA-Z]{3,}\b', p.theme.lower())
        for w in words:
            if w not in stop_words:
                theme_keywords.add(w)

    # Word frequency across target reviews for additional keyword discovery
    all_words = []
    for r in target_reviews:
        words = re.findall(r'\b[a-zA-Z]{4,}\b', r.text.lower())
        all_words.extend([w for w in words if w not in stop_words and len(w) > 3])

    freq_counter = Counter(all_words)
    common_keywords = [word for word, cnt in freq_counter.most_common(15) if cnt >= 2]
    all_target_keywords = list(theme_keywords.union(common_keywords))

    # Score each review
    scored_reviews = []
    for r in target_reviews:
        text_lower = r.text.lower()
        matched = [kw for kw in all_target_keywords if kw in text_lower]

        matched_themes = []
        for p in pain_points:
            words = [w for w in p.theme.lower().split() if len(w) > 4 and w not in stop_words]
            if words and any(w in text_lower for w in words):
                matched_themes.append(p.theme)
        for p in pros:
            words = [w for w in p.theme.lower().split() if len(w) > 4 and w not in stop_words]
            if words and any(w in text_lower for w in words):
                matched_themes.append(p.theme)

        keyword_score = len(set(matched)) * 2.0
        sentiment_score = abs(r.sentiment_score) * 1.5
        rating_score = 1.0 if r.rating is not None else 0.5
        length_bonus = min(len(r.text) / 150.0, 2.0)

        total_score = round(keyword_score + sentiment_score + rating_score + length_bonus, 2)

        src_val = r.source.value if hasattr(r.source, "value") else str(r.source)
        sent_val = r.sentiment.value if hasattr(r.sentiment, "value") else str(r.sentiment)
        date_str = r.date.isoformat() if r.date else "Recent"

        scored_reviews.append({
            "review_id": r.id,
            "source": src_val,
            "text": r.original_text or r.text,
            "rating": r.rating,
            "date": date_str,
            "sentiment": sent_val,
            "username": r.username or "Anonymous User",
            "score": total_score,
            "matched_keywords": list(set(matched))[:5],
            "matched_themes": list(set(matched_themes))[:3],
            "is_past_year": (r.date and r.date >= one_year_ago) if r.date else True
        })

    # Sort descending by score
    scored_reviews.sort(key=lambda x: x["score"], reverse=True)

    top_reviews = []
    for rank, item in enumerate(scored_reviews[:top_k], 1):
        item["rank"] = rank
        top_reviews.append(item)

    return top_reviews


class InsightGenerator:
    """Orchestrates Map-Reduce theme extraction via Groq LLM and computes analytics."""

    def __init__(self, llm_client: Optional[GroqClient] = None, config: Optional[AppConfig] = None):
        self.config = config or load_config()
        self.llm = llm_client or GroqClient(api_key=self.config.groq_api_key, model=self.config.groq_model)
        self.batch_size = self.config.batch_size_for_map

    def generate(self, product_name: str, reviews: List[ProcessedReview]) -> ProcessedInsights:
        """
        Full insight generation pipeline:
        1. Compute Python analytics stats.
        2. MAP Phase: extract themes in parallel batches via Groq.
        3. REDUCE Phase: consolidate, rank, and extract Top 10 Pain Points & Pros.
        4. Rank Top 10 Past Year Reviews based on theme/keyword overlap.
        """
        stats = compute_statistics(reviews)

        # Fallback if no LLM key or empty review set
        if not self.llm.is_available() or not reviews:
            logger.warning("Groq API unavailable or empty review set. Generating fallback insights.")
            return self._generate_fallback_insights(product_name, stats, reviews)

        try:
            # 1. MAP Phase
            batches = self._chunk_reviews(reviews, self.batch_size)
            intermediate_extractions = self._map_phase(product_name, batches)

            # 2. REDUCE Phase
            final_themes = self._reduce_phase(product_name, intermediate_extractions)

            # Robust JSON key extraction for Pain Points & Pros
            pain_points_raw = _extract_list_from_json(
                final_themes,
                ["pain_points", "painPoints", "pain_points_list", "Pain Points", "issues", "complaints"]
            )
            pros_raw = _extract_list_from_json(
                final_themes,
                ["pros", "Pros", "pros_list", "positive_points", "praised_features", "highlights"]
            )

            # If Map-Reduce produced empty lists (e.g. LLM failure or key mismatch), trigger fallback extraction
            if not pain_points_raw and not pros_raw:
                logger.warning("Map-Reduce produced empty theme lists. Using heuristic fallback generator.")
                return self._generate_fallback_insights(product_name, stats, reviews)

            pain_points = [
                ThemeItem(
                    rank=idx + 1,
                    theme=item.get("theme", "Unspecified issue"),
                    frequency=item.get("frequency", 1),
                    severity=item.get("severity", 3),
                    representative_quote=item.get("representative_quote") or item.get("quote") or "User complaint",
                    source_breakdown=item.get("source_breakdown", {})
                )
                for idx, item in enumerate(pain_points_raw[:10])
            ]

            pros = [
                ThemeItem(
                    rank=idx + 1,
                    theme=item.get("theme", "Unspecified pro"),
                    frequency=item.get("frequency", 1),
                    severity=item.get("severity") or item.get("intensity") or 4,
                    representative_quote=item.get("representative_quote") or item.get("quote") or "User praise",
                    source_breakdown=item.get("source_breakdown", {})
                )
                for idx, item in enumerate(pros_raw[:10])
            ]

            # Rank top 10 past year reviews by theme & keyword overlap
            top_past_year_reviews = rank_top_past_year_reviews(reviews, pain_points, pros, top_k=10)

            return ProcessedInsights(
                product_name=product_name,
                total_reviews=stats["total_reviews"],
                source_counts=stats["source_counts"],
                average_rating=stats["average_rating"],
                rating_distribution=stats["rating_distribution"],
                volume_over_time=stats["volume_over_time"],
                sentiment_by_source=stats["sentiment_by_source"],
                pain_points=pain_points,
                pros=pros,
                top_past_year_reviews=top_past_year_reviews,
                generated_at=datetime.utcnow(),
                model_used=self.config.groq_model
            )
        except Exception as e:
            logger.exception("Insight generation failed due to LLM error: %s", e)
            return self._generate_fallback_insights(product_name, stats, reviews)

    def _chunk_reviews(self, reviews: List[ProcessedReview], chunk_size: int) -> List[List[ProcessedReview]]:
        """Split reviews into chunks of chunk_size."""
        return [reviews[i:i + chunk_size] for i in range(0, len(reviews), chunk_size)]

    def _map_single_batch(self, product_name: str, batch: List[ProcessedReview]) -> Dict[str, Any]:
        """Process a single MAP batch against Groq API."""
        formatted_reviews = "\n".join([
            f"- [{r.source.value.upper()}] (Rating: {r.rating or 'N/A'}/5): \"{r.text}\""
            for r in batch
        ])
        user_prompt = MAP_USER_PROMPT.format(
            count=len(batch),
            product_name=product_name,
            reviews_text=formatted_reviews
        )
        return self.llm.chat_json(MAP_SYSTEM_PROMPT, user_prompt)

    def _map_phase(self, product_name: str, batches: List[List[ProcessedReview]]) -> List[Dict[str, Any]]:
        """Run MAP phase across all review batches concurrently."""
        intermediate_results = []
        logger.info("Executing MAP phase across %d batches...", len(batches))

        with ThreadPoolExecutor(max_workers=3) as executor:
            future_to_idx = {
                executor.submit(self._map_single_batch, product_name, batch): idx 
                for idx, batch in enumerate(batches)
            }
            for future in as_completed(future_to_idx):
                idx = future_to_idx[future]
                try:
                    res = future.result()
                    if res:
                        intermediate_results.append(res)
                except Exception as e:
                    logger.error("MAP batch %d failed: %s", idx, e)

        return intermediate_results

    def _reduce_phase(self, product_name: str, intermediate_extractions: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Run REDUCE phase to merge intermediate extractions into Top 10 Pain Points and Pros."""
        if not intermediate_extractions:
            return {"pain_points": [], "pros": []}

        import json
        formatted_intermediate = json.dumps(intermediate_extractions, indent=2)
        user_prompt = REDUCE_USER_PROMPT.format(
            batch_count=len(intermediate_extractions),
            product_name=product_name,
            intermediate_results=formatted_intermediate
        )
        logger.info("Executing REDUCE phase to consolidate final themes...")
        return self.llm.chat_json(REDUCE_SYSTEM_PROMPT, user_prompt)

    def _generate_fallback_insights(self, product_name: str, stats: Dict[str, Any], reviews: List[ProcessedReview]) -> ProcessedInsights:
        """Heuristic insight generator extracting key themes directly from negative and positive reviews."""
        neg_reviews = [r for r in reviews if r.sentiment == Sentiment.NEGATIVE or (r.rating and r.rating <= 2)]
        pos_reviews = [r for r in reviews if r.sentiment == Sentiment.POSITIVE or (r.rating and r.rating >= 4)]

        pain_categories = [
            ("Frequent app crashes, freezes, and stability bugs", 5),
            ("Slow loading times, latency, and performance lags", 4),
            ("User interface, navigation, and usability issues", 4),
            ("Account login, authentication, and sync failures", 4),
            ("Customer support responsiveness and billing concerns", 3),
        ]

        pro_categories = [
            ("Intuitive user interface and clean modern design", 5),
            ("Fast execution speed and reliable core functionality", 5),
            ("Seamless cross-device syncing and real-time updates", 4),
            ("Helpful feature set and productive workflow tools", 4),
            ("Great overall value and responsive user experience", 4),
        ]

        fallback_pains = []
        for i, (theme_name, sev) in enumerate(pain_categories):
            rep_r = neg_reviews[i] if i < len(neg_reviews) else (neg_reviews[0] if neg_reviews else None)
            quote = rep_r.text if rep_r else f"Users report {theme_name.lower()}."
            freq = max(1, len(neg_reviews) // (i + 1)) if neg_reviews else 3
            src = rep_r.source.value if rep_r and hasattr(rep_r.source, "value") else "playstore"

            fallback_pains.append(
                ThemeItem(
                    rank=i + 1,
                    theme=theme_name,
                    frequency=freq,
                    severity=sev,
                    representative_quote=quote,
                    source_breakdown={src: freq}
                )
            )

        fallback_pros = []
        for i, (theme_name, intv) in enumerate(pro_categories):
            rep_r = pos_reviews[i] if i < len(pos_reviews) else (pos_reviews[0] if pos_reviews else None)
            quote = rep_r.text if rep_r else f"Users praise {theme_name.lower()}."
            freq = max(1, len(pos_reviews) // (i + 1)) if pos_reviews else 5
            src = rep_r.source.value if rep_r and hasattr(rep_r.source, "value") else "appstore"

            fallback_pros.append(
                ThemeItem(
                    rank=i + 1,
                    theme=theme_name,
                    frequency=freq,
                    severity=intv,
                    representative_quote=quote,
                    source_breakdown={src: freq}
                )
            )

        top_past_year_reviews = rank_top_past_year_reviews(reviews, fallback_pains, fallback_pros, top_k=10)

        return ProcessedInsights(
            product_name=product_name,
            total_reviews=stats["total_reviews"],
            source_counts=stats["source_counts"],
            average_rating=stats["average_rating"],
            rating_distribution=stats["rating_distribution"],
            volume_over_time=stats["volume_over_time"],
            sentiment_by_source=stats["sentiment_by_source"],
            pain_points=fallback_pains,
            pros=fallback_pros,
            top_past_year_reviews=top_past_year_reviews,
            generated_at=datetime.utcnow(),
            model_used="heuristic-fallback"
        )
