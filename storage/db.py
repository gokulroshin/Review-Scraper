import os
import re
import json
import sqlite3
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional, List, Dict, Any, Union
from contextlib import contextmanager

from models import RawReview, ProcessedReview, ProcessedInsights, Source, Sentiment

logger = logging.getLogger("storage.db")


def slugify_product_name(product_name: str) -> str:
    """
    Sanitize product name into a safe slug suitable for SQLite product_id,
    file paths, and ChromaDB collection names.
    Rule: Lowercase, 3-63 chars, alphanumeric/underscores/hyphens, start/end alphanumeric.
    """
    if not product_name:
        return "app-product"
    
    slug = product_name.lower().strip()
    # Replace invalid chars with hyphen
    slug = re.sub(r'[^a-z0-9_-]', '-', slug)
    # Collapse multiple hyphens
    slug = re.sub(r'-+', '-', slug)
    # Strip leading/trailing non-alphanumeric
    slug = slug.strip('-_')
    
    if len(slug) < 3:
        slug = f"{slug}-app"
    elif len(slug) > 63:
        slug = slug[:63].rstrip('-_')
        
    return slug


class DatabaseManager:
    """SQLite Database Manager for Review Intelligence Tool."""

    def __init__(self, db_path: str = "./data/reviews.db"):
        self.db_path = db_path
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self._init_tables()

    @contextmanager
    def get_connection(self):
        """Context manager providing configured SQLite connection with WAL mode enabled."""
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA foreign_keys=ON;")
            conn.execute("PRAGMA busy_timeout=30000;")
            yield conn
            conn.commit()
        except Exception as e:
            conn.rollback()
            logger.error("Database transaction failed: %s", e)
            raise
        finally:
            conn.close()

    def _init_tables(self):
        """Initialize database schema and indexes."""
        with self.get_connection() as conn:
            cursor = conn.cursor()

            # 1. PRODUCTS Table
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS products (
                product_id TEXT PRIMARY KEY,
                product_name TEXT NOT NULL,
                icon_url TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_scraped_at TIMESTAMP
            );
            """)

            # 2. REVIEWS Table
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS reviews (
                review_id TEXT PRIMARY KEY,
                product_id TEXT NOT NULL,
                source TEXT NOT NULL,
                text TEXT NOT NULL,
                original_text TEXT,
                rating INTEGER,
                date TEXT,
                username TEXT,
                app_version TEXT,
                thumbs_up INTEGER,
                subreddit TEXT,
                permalink TEXT,
                sentiment TEXT,
                sentiment_score REAL,
                scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (product_id) REFERENCES products(product_id) ON DELETE CASCADE
            );
            """)

            # 3. INSIGHTS Table
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS insights (
                insight_id TEXT PRIMARY KEY,
                product_id TEXT NOT NULL,
                insight_type TEXT NOT NULL,
                data_json TEXT NOT NULL,
                generated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                model_used TEXT,
                review_count INTEGER,
                FOREIGN KEY (product_id) REFERENCES products(product_id) ON DELETE CASCADE
            );
            """)

            # 4. SCRAPE_JOBS Table
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS scrape_jobs (
                job_id TEXT PRIMARY KEY,
                product_id TEXT NOT NULL,
                status TEXT NOT NULL,
                sources_json TEXT NOT NULL,
                total_reviews INTEGER DEFAULT 0,
                error_message TEXT,
                started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                completed_at TIMESTAMP,
                FOREIGN KEY (product_id) REFERENCES products(product_id) ON DELETE CASCADE
            );
            """)

            # Indexes
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_reviews_product ON reviews(product_id);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_reviews_source ON reviews(product_id, source);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_reviews_date ON reviews(product_id, date);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_reviews_sentiment ON reviews(product_id, sentiment);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_insights_product ON insights(product_id, insight_type);")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_jobs_product ON scrape_jobs(product_id, status);")

        logger.info("Database initialized with 4 tables and 6 indexes at %s", self.db_path)

    # -------------------------------------------------------------------------
    # Product CRUD Operations
    # -------------------------------------------------------------------------
    def save_product(self, product_id: str, product_name: str, icon_url: Optional[str] = None) -> bool:
        """Upsert a product record."""
        now = datetime.now(timezone.utc).isoformat()
        with self.get_connection() as conn:
            conn.execute("""
            INSERT INTO products (product_id, product_name, icon_url, last_scraped_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(product_id) DO UPDATE SET
                product_name = excluded.product_name,
                icon_url = COALESCE(excluded.icon_url, products.icon_url),
                last_scraped_at = excluded.last_scraped_at;
            """, (product_id, product_name, icon_url, now))
        return True

    def get_product(self, product_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve a product by its product_id slug."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM products WHERE product_id = ?;", (product_id,))
            row = cursor.fetchone()
            return dict(row) if row else None

    def list_products(self) -> List[Dict[str, Any]]:
        """List all products in the database."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM products ORDER BY last_scraped_at DESC;")
            return [dict(row) for row in cursor.fetchall()]

    # -------------------------------------------------------------------------
    # Review CRUD Operations
    # -------------------------------------------------------------------------
    def save_reviews(self, product_id: str, reviews: List[Union[RawReview, ProcessedReview, Dict[str, Any]]], product_name: Optional[str] = None) -> int:
        """
        Upsert a list of reviews for a product. Automatically registers the product if missing.
        Returns count of reviews saved.
        """
        if not reviews:
            return 0

        p_name = product_name or product_id
        self.save_product(product_id, p_name)

        now = datetime.now(timezone.utc).isoformat()
        saved_count = 0

        with self.get_connection() as conn:
            cursor = conn.cursor()
            for r in reviews:
                if isinstance(r, (RawReview, ProcessedReview)):
                    r_dict = r.to_dict()
                elif isinstance(r, dict):
                    r_dict = r
                else:
                    continue

                review_id = r_dict.get("id") or f"{r_dict.get('source')}:{hash(r_dict.get('text', ''))}"
                source = r_dict.get("source")
                if isinstance(source, Source):
                    source = source.value
                
                text = r_dict.get("text", "")
                original_text = r_dict.get("original_text", text)
                rating = r_dict.get("rating")
                r_date = r_dict.get("date")
                username = r_dict.get("username")
                app_version = r_dict.get("app_version")
                thumbs_up = r_dict.get("thumbs_up")
                subreddit = r_dict.get("subreddit")
                permalink = r_dict.get("permalink")
                sentiment = r_dict.get("sentiment", "neutral")
                if isinstance(sentiment, Sentiment):
                    sentiment = sentiment.value
                sentiment_score = r_dict.get("sentiment_score", 0.0)

                cursor.execute("""
                INSERT INTO reviews (
                    review_id, product_id, source, text, original_text, rating, date,
                    username, app_version, thumbs_up, subreddit, permalink, sentiment,
                    sentiment_score, scraped_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(review_id) DO UPDATE SET
                    text = excluded.text,
                    original_text = excluded.original_text,
                    rating = excluded.rating,
                    sentiment = excluded.sentiment,
                    sentiment_score = excluded.sentiment_score,
                    scraped_at = excluded.scraped_at;
                """, (
                    review_id, product_id, str(source), text, original_text, rating, str(r_date) if r_date else None,
                    username, app_version, thumbs_up, subreddit, permalink, str(sentiment),
                    float(sentiment_score), now
                ))
                saved_count += 1

            # Update last_scraped_at on product
            cursor.execute("UPDATE products SET last_scraped_at = ? WHERE product_id = ?;", (now, product_id))

        return saved_count

    def get_reviews(self, product_id: str, source: Optional[str] = None) -> List[Dict[str, Any]]:
        """Retrieve reviews for a product, optionally filtered by source."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            if source:
                cursor.execute("SELECT * FROM reviews WHERE product_id = ? AND source = ? ORDER BY date DESC;", (product_id, source))
            else:
                cursor.execute("SELECT * FROM reviews WHERE product_id = ? ORDER BY date DESC;", (product_id,))
            return [dict(row) for row in cursor.fetchall()]

    def get_review_count(self, product_id: str) -> int:
        """Count total reviews stored for a product."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM reviews WHERE product_id = ?;", (product_id,))
            return cursor.fetchone()[0]

    def delete_reviews(self, product_id: str) -> bool:
        """Delete all reviews stored for a product."""
        with self.get_connection() as conn:
            conn.execute("DELETE FROM reviews WHERE product_id = ?;", (product_id,))
        return True

    # -------------------------------------------------------------------------
    # Insight CRUD Operations
    # -------------------------------------------------------------------------
    def save_insights(self, product_id: str, insights: ProcessedInsights, insight_type: str = "full") -> bool:
        """Save structured ProcessedInsights JSON blob to SQLite."""
        insight_id = f"{product_id}:{insight_type}"
        data_json = json.dumps(insights.to_dict())
        now = datetime.now(timezone.utc).isoformat()

        self.save_product(product_id, insights.product_name)

        with self.get_connection() as conn:
            conn.execute("""
            INSERT INTO insights (
                insight_id, product_id, insight_type, data_json, generated_at, model_used, review_count
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(insight_id) DO UPDATE SET
                data_json = excluded.data_json,
                generated_at = excluded.generated_at,
                model_used = excluded.model_used,
                review_count = excluded.review_count;
            """, (insight_id, product_id, insight_type, data_json, now, insights.model_used, insights.total_reviews))
        return True

    def get_insights(self, product_id: str, insight_type: str = "full") -> Optional[ProcessedInsights]:
        """Retrieve and deserialize ProcessedInsights for a product."""
        insight_id = f"{product_id}:{insight_type}"
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT data_json FROM insights WHERE insight_id = ?;", (insight_id,))
            row = cursor.fetchone()
            if not row:
                return None
            data = json.loads(row["data_json"])
            return ProcessedInsights.from_dict(data)

    def is_cache_fresh(self, product_id: str, ttl_hours: int = 24) -> bool:
        """
        Check if cached product data and insights are fresh within the TTL window.
        Returns True if fresh, False if missing or expired.
        """
        product = self.get_product(product_id)
        if not product or not product.get("last_scraped_at"):
            return False

        last_scraped_str = product["last_scraped_at"]
        try:
            # Handle ISO string with or without timezone
            if "T" in last_scraped_str:
                last_scraped = datetime.fromisoformat(last_scraped_str.replace("Z", "+00:00"))
            else:
                last_scraped = datetime.strptime(last_scraped_str, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return False

        if last_scraped.tzinfo is None:
            last_scraped = last_scraped.replace(tzinfo=timezone.utc)

        now = datetime.now(timezone.utc)
        return (now - last_scraped) < timedelta(hours=ttl_hours)

    # -------------------------------------------------------------------------
    # Scrape Job Operations
    # -------------------------------------------------------------------------
    def create_job(self, job_id: str, product_id: str, sources: List[str]) -> bool:
        """Record the initiation of a new scraping job."""
        sources_json = json.dumps(sources)
        now = datetime.now(timezone.utc).isoformat()
        with self.get_connection() as conn:
            conn.execute("""
            INSERT INTO scrape_jobs (job_id, product_id, status, sources_json, started_at)
            VALUES (?, ?, 'running', ?, ?);
            """, (job_id, product_id, sources_json, now))
        return True

    def update_job_status(self, job_id: str, status: str, total_reviews: int = 0, error_message: Optional[str] = None) -> bool:
        """Update status and completion time of a scraping job."""
        now = datetime.now(timezone.utc).isoformat()
        with self.get_connection() as conn:
            conn.execute("""
            UPDATE scrape_jobs
            SET status = ?, total_reviews = ?, error_message = ?, completed_at = ?
            WHERE job_id = ?;
            """, (status, total_reviews, error_message, now, job_id))
        return True

    def get_latest_job(self, product_id: str) -> Optional[Dict[str, Any]]:
        """Fetch the most recent scrape job for a product."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM scrape_jobs WHERE product_id = ? ORDER BY started_at DESC LIMIT 1;", (product_id,))
            row = cursor.fetchone()
            return dict(row) if row else None
