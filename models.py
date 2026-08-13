import json
from dataclasses import dataclass, field, asdict
from datetime import date, datetime
from enum import Enum
from typing import Optional, List, Dict, Any, Union


class Source(str, Enum):
    PLAYSTORE = "playstore"
    APPSTORE = "appstore"
    REDDIT = "reddit"


class Sentiment(str, Enum):
    POSITIVE = "positive"
    NEUTRAL = "neutral"
    NEGATIVE = "negative"


@dataclass
class AppCandidate:
    """Result of searching for a product on a platform."""
    source: Source
    app_id: str
    name: str
    icon_url: Optional[str] = None
    description: Optional[str] = None
    developer: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["source"] = self.source.value if isinstance(self.source, Source) else self.source
        return d

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "AppCandidate":
        data = data.copy()
        if "source" in data and isinstance(data["source"], str):
            data["source"] = Source(data["source"])
        return cls(**data)


@dataclass
class RawReview:
    """A single review as scraped from a source, before processing."""
    id: str
    source: Source
    text: str
    rating: Optional[int] = None          # 1-5, None for Reddit
    date: Optional[date] = None
    username: Optional[str] = None
    app_version: Optional[str] = None
    thumbs_up: Optional[int] = None
    subreddit: Optional[str] = None       # Reddit only
    permalink: Optional[str] = None       # Reddit only

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["source"] = self.source.value if isinstance(self.source, Source) else self.source
        if isinstance(self.date, (date, datetime)):
            d["date"] = self.date.isoformat()
        return d

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RawReview":
        data = data.copy()
        if "source" in data and isinstance(data["source"], str):
            data["source"] = Source(data["source"])
        if "date" in data and isinstance(data["date"], str) and data["date"]:
            data["date"] = date.fromisoformat(data["date"].split("T")[0])
        return cls(**data)


@dataclass
class ProcessedReview:
    """A review after text cleaning and sentiment analysis."""
    id: str
    source: Source
    text: str                              # Cleaned text
    original_text: str                     # Preserved original text
    rating: Optional[int] = None
    date: Optional[date] = None
    sentiment: Sentiment = Sentiment.NEUTRAL
    sentiment_score: float = 0.0           # -1.0 to 1.0
    username: Optional[str] = None
    app_version: Optional[str] = None
    subreddit: Optional[str] = None
    permalink: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["source"] = self.source.value if isinstance(self.source, Source) else self.source
        d["sentiment"] = self.sentiment.value if isinstance(self.sentiment, Sentiment) else self.sentiment
        if isinstance(self.date, (date, datetime)):
            d["date"] = self.date.isoformat()
        return d

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ProcessedReview":
        data = data.copy()
        if "source" in data and isinstance(data["source"], str):
            data["source"] = Source(data["source"])
        if "sentiment" in data and isinstance(data["sentiment"], str):
            data["sentiment"] = Sentiment(data["sentiment"])
        if "date" in data and isinstance(data["date"], str) and data["date"]:
            data["date"] = date.fromisoformat(data["date"].split("T")[0])
        return cls(**data)


@dataclass
class ThemeItem:
    """A single pain point or pro identified from reviews."""
    rank: int
    theme: str                             # e.g., "Frequent crashes on Android 14"
    frequency: int                         # Approximate count of reviews mentioning this
    severity: int                          # 1-5 scale (severity for pain points, positive intensity for pros)
    representative_quote: str              # Verbatim review excerpt
    source_breakdown: Dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ThemeItem":
        return cls(**data)


@dataclass
class ProcessedInsights:
    """Complete analysis output for a product."""
    product_name: str
    total_reviews: int
    source_counts: Dict[str, int]          # e.g. {"playstore": 500, "appstore": 300, "reddit": 200}
    average_rating: float                  # Overall average rating (app stores)
    rating_distribution: Dict[int, int]    # {1: 60, 2: 90, 3: 150, 4: 280, 5: 420}
    volume_over_time: List[Dict[str, Any]] # [{"date": "2026-01", "count": 45}, ...]
    sentiment_by_source: Dict[str, Dict[str, int]] # {"playstore": {"positive": 60, ...}}
    pain_points: List[ThemeItem] = field(default_factory=list)
    pros: List[ThemeItem] = field(default_factory=list)
    top_past_year_reviews: List[Dict[str, Any]] = field(default_factory=list)
    generated_at: datetime = field(default_factory=datetime.utcnow)
    model_used: str = "llama-3.3-70b-versatile"

    def to_dict(self) -> Dict[str, Any]:
        d = {
            "product_name": self.product_name,
            "total_reviews": self.total_reviews,
            "source_counts": self.source_counts,
            "average_rating": self.average_rating,
            "rating_distribution": {str(k): v for k, v in self.rating_distribution.items()},
            "volume_over_time": self.volume_over_time,
            "sentiment_by_source": self.sentiment_by_source,
            "pain_points": [p.to_dict() for p in self.pain_points],
            "pros": [p.to_dict() for p in self.pros],
            "top_past_year_reviews": self.top_past_year_reviews,
            "generated_at": self.generated_at.isoformat() if isinstance(self.generated_at, (date, datetime)) else str(self.generated_at),
            "model_used": self.model_used
        }
        return d

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ProcessedInsights":
        data = data.copy()
        if "pain_points" in data:
            data["pain_points"] = [ThemeItem.from_dict(p) if isinstance(p, dict) else p for p in data["pain_points"]]
        if "pros" in data:
            data["pros"] = [ThemeItem.from_dict(p) if isinstance(p, dict) else p for p in data["pros"]]
        if "top_past_year_reviews" not in data:
            data["top_past_year_reviews"] = []
        if "rating_distribution" in data and isinstance(data["rating_distribution"], dict):
            data["rating_distribution"] = {int(k): v for k, v in data["rating_distribution"].items()}
        if "generated_at" in data and isinstance(data["generated_at"], str):
            try:
                data["generated_at"] = datetime.fromisoformat(data["generated_at"])
            except ValueError:
                data["generated_at"] = datetime.utcnow()
        return cls(**data)


@dataclass
class QAResponse:
    """Response from the RAG Q&A pipeline."""
    answer: str
    sources: List[Dict[str, Any]]          # [{text, source, rating, date}, ...]
    confidence: float                      # 0.0 to 1.0
    query: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "QAResponse":
        return cls(**data)
