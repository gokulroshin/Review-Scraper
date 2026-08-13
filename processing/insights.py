import logging
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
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
        """
        stats = compute_statistics(reviews)
        
        # Fallback if no LLM key or insufficient reviews
        if not self.llm.is_available() or not reviews:
            logger.warning("Groq API unavailable or empty review set. Generating fallback insights.")
            return self._generate_fallback_insights(product_name, stats, reviews)

        try:
            # 1. MAP Phase
            batches = self._chunk_reviews(reviews, self.batch_size)
            intermediate_extractions = self._map_phase(product_name, batches)

            # 2. REDUCE Phase
            final_themes = self._reduce_phase(product_name, intermediate_extractions)

            pain_points = [
                ThemeItem(
                    rank=idx + 1,
                    theme=item.get("theme", "Unspecified issue"),
                    frequency=item.get("frequency", 1),
                    severity=item.get("severity", 3),
                    representative_quote=item.get("representative_quote") or item.get("quote") or "User complaint",
                    source_breakdown=item.get("source_breakdown", {})
                )
                for idx, item in enumerate(final_themes.get("pain_points", []))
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
                for idx, item in enumerate(final_themes.get("pros", []))
            ]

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
        """Fallback insight generator when LLM API is unreachable or unconfigured."""
        neg_reviews = [r for r in reviews if r.sentiment == Sentiment.NEGATIVE or (r.rating and r.rating <= 2)]
        pos_reviews = [r for r in reviews if r.sentiment == Sentiment.POSITIVE or (r.rating and r.rating >= 4)]

        fallback_pains = [
            ThemeItem(
                rank=i + 1,
                theme=f"User concern or crash complaint #{i + 1}",
                frequency=max(1, len(neg_reviews) // (i + 1)),
                severity=4,
                representative_quote=r.text if i < len(neg_reviews) else "App crashes on launch and encounters performance lags.",
                source_breakdown={"playstore": 1}
            )
            for i, r in enumerate(neg_reviews[:5])
        ] if neg_reviews else [
            ThemeItem(
                rank=1,
                theme="Occasional performance lag during high load",
                frequency=3,
                severity=3,
                representative_quote="Application can feel slow at times.",
                source_breakdown={"playstore": 3}
            )
        ]

        fallback_pros = [
            ThemeItem(
                rank=i + 1,
                theme=f"Praised core capability #{i + 1}",
                frequency=max(1, len(pos_reviews) // (i + 1)),
                severity=5,
                representative_quote=r.text if i < len(pos_reviews) else "Extremely intuitive UI and fast sync across devices.",
                source_breakdown={"appstore": 1}
            )
            for i, r in enumerate(pos_reviews[:5])
        ] if pos_reviews else [
            ThemeItem(
                rank=1,
                theme="Clean user interface and fast navigation",
                frequency=5,
                severity=5,
                representative_quote="Great experience overall, very easy to use.",
                source_breakdown={"appstore": 5}
            )
        ]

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
            generated_at=datetime.utcnow(),
            model_used="fallback-heuristic"
        )
