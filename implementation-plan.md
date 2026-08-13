# Implementation Plan: AI-Powered Product Review Intelligence Tool

> **Version:** 1.0  
> **Created:** 2026-08-12  
> **Estimated Total Duration:** 5–7 working days  
> **Phases:** 7 (sequential, with defined entry/exit criteria)

---

## How to Use This Plan

Each phase is designed to produce a **working, testable increment**. You can demo the application at the end of every phase — it just does progressively more. The phases are strictly ordered; each depends on the previous one's deliverables.

```mermaid
gantt
    title Implementation Timeline
    dateFormat  YYYY-MM-DD
    axisFormat  %a %d

    section Phase 1
    Project scaffolding & config       :p1, 2026-08-13, 0.5d

    section Phase 2
    Storage layer & data models        :p2, after p1, 0.5d

    section Phase 3
    Scraper subsystem                  :p3, after p2, 1.5d

    section Phase 4
    Processing pipeline                :p4, after p3, 1.5d

    section Phase 5
    RAG & Q&A engine                   :p5, after p4, 1d

    section Phase 6
    Dashboard UI & chat                :p6, after p5, 1d

    section Phase 7
    Export, polish & deployment         :p7, after p6, 1d
```

---

## Phase 1: Project Scaffolding & Configuration

> **Goal:** A runnable Streamlit app with `streamlit run app.py` — shows a blank page with a title, and all configuration/secrets load correctly.  
> **Duration:** ~0.5 day  
> **Dependencies:** None

### 1.1 Tasks

| # | Task | File(s) | Details |
|---|---|---|---|
| 1.1.1 | Create project directory structure | All directories | Create every folder from the module breakdown: `scrapers/`, `processing/`, `rag/`, `ui/`, `storage/`, `export/`, plus `__init__.py` files |
| 1.1.2 | Write `requirements.txt` | `requirements.txt` | Pin all dependencies with minimum versions (see Architecture Appendix A) |
| 1.1.3 | Create virtual environment & install | — | `python -m venv venv && pip install -r requirements.txt` |
| 1.1.4 | Implement `config.py` | `config.py` | `AppConfig` dataclass with all tunables; load from `.env` → `secrets.toml` → env vars hierarchy; validate required keys at startup |
| 1.1.5 | Create `.env.example` | `.env.example` | Template with all env vars documented |
| 1.1.6 | Create `.streamlit/config.toml` | `.streamlit/config.toml` | Theme configuration (dark mode, accent color) |
| 1.1.7 | Create `.gitignore` | `.gitignore` | Ignore `venv/`, `.env`, `data/`, `__pycache__/`, `.streamlit/secrets.toml` |
| 1.1.8 | Create minimal `app.py` | `app.py` | Streamlit entry point that loads config, displays page title, initializes session state skeleton |
| 1.1.9 | Set up logging | `config.py` | Configure Python `logging` module with level from config |

### 1.2 Implementation Details

**`config.py` — Configuration loader:**
```python
import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()

@dataclass
class AppConfig:
    groq_api_key: str
    reddit_client_id: str
    reddit_client_secret: str
    reddit_user_agent: str = "review-scraper/1.0"
    max_reviews_per_source: int = 500
    scrape_cache_ttl_hours: int = 24
    request_delay_seconds: float = 1.0
    max_retries: int = 3
    groq_model: str = "llama-3.3-70b-versatile"
    llm_temperature: float = 0.3
    llm_max_tokens: int = 4096
    batch_size_for_map: int = 50
    embedding_model: str = "all-MiniLM-L6-v2"
    embedding_batch_size: int = 64
    rag_top_k: int = 10
    rag_min_similarity: float = 0.3
    data_dir: str = "./data"
    sqlite_db_name: str = "reviews.db"
    chroma_dir: str = "./data/chroma"
    log_level: str = "INFO"

def load_config() -> AppConfig:
    """Load config with .env → secrets.toml → env vars precedence."""
    ...
```

**`app.py` — Minimal entry point:**
```python
import streamlit as st
from config import load_config

st.set_page_config(page_title="Review Intelligence", layout="wide")
config = load_config()
st.title("🔍 Product Review Intelligence")
```

### 1.3 Exit Criteria

- [ ] `streamlit run app.py` launches without errors
- [ ] Config loads from `.env` file correctly
- [ ] Missing required API keys produce a clear error message (not a crash)
- [ ] All project directories and `__init__.py` files exist
- [ ] `pip install -r requirements.txt` completes without errors

---

## Phase 2: Storage Layer & Data Models

> **Goal:** SQLite database initializes on first run, all data models are defined, and CRUD operations work for reviews/insights/products.  
> **Duration:** ~0.5 day  
> **Dependencies:** Phase 1 complete

### 2.1 Tasks

| # | Task | File(s) | Details |
|---|---|---|---|
| 2.1.1 | Define all data models | `models.py` (new, project root) | `Source`, `Sentiment` enums; `AppCandidate`, `RawReview`, `ProcessedReview`, `ThemeItem`, `ProcessedInsights`, `QAResponse` dataclasses |
| 2.1.2 | Implement SQLite database manager | `storage/db.py` | Connection management, table creation (PRODUCTS, REVIEWS, INSIGHTS, SCRAPE_JOBS), all indexes |
| 2.1.3 | Implement review CRUD operations | `storage/db.py` | `save_reviews()`, `get_reviews()`, `get_review_count()`, `delete_reviews()` |
| 2.1.4 | Implement insight CRUD operations | `storage/db.py` | `save_insights()`, `get_insights()`, `is_cache_fresh()` |
| 2.1.5 | Implement product CRUD operations | `storage/db.py` | `save_product()`, `get_product()`, `list_products()` |
| 2.1.6 | Implement scrape job tracking | `storage/db.py` | `create_job()`, `update_job_status()`, `get_latest_job()` |
| 2.1.7 | Add cache TTL checking | `storage/db.py` | `is_cache_fresh(product_id, ttl_hours)` — compare `last_scraped_at` with current time |
| 2.1.8 | Write unit tests for storage | `tests/test_storage.py` | Test all CRUD operations against an in-memory SQLite DB |

### 2.2 Implementation Details

**`storage/db.py` — Database manager:**
```python
class DatabaseManager:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self._init_tables()

    def _init_tables(self):
        """Create tables and indexes if they don't exist."""
        ...

    def save_reviews(self, product_id: str, reviews: List[RawReview]) -> int:
        """Upsert reviews. Returns count of new reviews inserted."""
        ...

    def is_cache_fresh(self, product_id: str, ttl_hours: int) -> bool:
        """Check if cached data for a product is within TTL."""
        ...
```

**Serialization approach:** `ProcessedInsights` and `ThemeItem` lists are stored as JSON blobs in the `INSIGHTS.data_json` column. This avoids complex joins and makes the schema simpler for a cache-oriented use case.

### 2.3 Exit Criteria

- [ ] `DatabaseManager` creates all 4 tables on first instantiation
- [ ] All indexes are created (6 indexes per the architecture doc)
- [ ] Reviews can be saved, retrieved by product, and deleted
- [ ] Insights can be saved and retrieved by product + type
- [ ] Cache freshness check returns `True` within TTL and `False` after
- [ ] All unit tests pass

---

## Phase 3: Scraper Subsystem

> **Goal:** Given a product name, the app can search for matching apps/subreddits and scrape reviews from all 3 sources into SQLite.  
> **Duration:** ~1.5 days  
> **Dependencies:** Phase 2 complete

### 3.1 Tasks

| # | Task | File(s) | Details |
|---|---|---|---|
| 3.1.1 | Define `BaseScraper` abstract class | `scrapers/base.py` | Abstract methods: `search()`, `scrape_reviews()`, `is_available()`; shared retry decorator |
| 3.1.2 | Implement retry/backoff decorator | `scrapers/base.py` | Using `tenacity`: exponential backoff, max 3 retries, retry on network errors |
| 3.1.3 | Implement `PlayStoreScraper` | `scrapers/playstore.py` | Search via `google_play_scraper.search()`, reviews via `google_play_scraper.reviews()`, field mapping to `RawReview` |
| 3.1.4 | Implement `AppStoreScraper` | `scrapers/appstore.py` | Search and review fetching via `app_store_scraper`, field mapping to `RawReview` |
| 3.1.5 | Implement `RedditScraper` | `scrapers/reddit.py` | PRAW setup, search across `r/all`, extract posts + comments, relevance filtering (≥3 upvotes, ≥50 chars), field mapping |
| 3.1.6 | Implement `ScraperRegistry` | `scrapers/__init__.py` | Registry pattern: `register()`, `get_all()`, `get()`; auto-register all 3 scrapers |
| 3.1.7 | Implement scraper orchestrator | `scrapers/orchestrator.py` (new) | `scrape_all(product_name)` — runs all available scrapers via `ThreadPoolExecutor`, collects results + warnings, enforces minimum viability (≥10 reviews) |
| 3.1.8 | Wire scrapers into `app.py` | `app.py` | Add search input, disambiguation UI (if multiple candidates), progress indicators during scraping |
| 3.1.9 | Test each scraper individually | `tests/test_scrapers.py` | Manual integration tests with a known product (e.g., "WhatsApp") |

### 3.2 Implementation Details

**`scrapers/base.py` — Abstract base with retry:**
```python
from abc import ABC, abstractmethod
from tenacity import retry, stop_after_attempt, wait_exponential

class BaseScraper(ABC):
    @property
    @abstractmethod
    def source_name(self) -> str: ...

    @abstractmethod
    def search(self, product_name: str) -> List[AppCandidate]: ...

    @abstractmethod
    def scrape_reviews(self, app_id: str, count: int = 500, 
                       since: Optional[date] = None) -> List[RawReview]: ...

    @abstractmethod
    def is_available(self) -> bool: ...

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, max=10))
    def _request_with_retry(self, func, *args, **kwargs):
        """Shared retry wrapper for any network call."""
        return func(*args, **kwargs)
```

**`scrapers/orchestrator.py` — Parallel execution:**
```python
from concurrent.futures import ThreadPoolExecutor, as_completed

def scrape_all(product_name: str, registry: ScraperRegistry, 
               config: AppConfig) -> Tuple[List[RawReview], List[str]]:
    all_reviews = []
    warnings = []

    with ThreadPoolExecutor(max_workers=3) as executor:
        futures = {}
        for scraper in registry.get_all():
            if not scraper.is_available():
                warnings.append(f"{scraper.source_name}: skipped (not configured)")
                continue
            future = executor.submit(_scrape_single, scraper, product_name, config)
            futures[future] = scraper.source_name
        
        for future in as_completed(futures):
            source = futures[future]
            try:
                reviews = future.result()
                all_reviews.extend(reviews)
            except Exception as e:
                warnings.append(f"{source}: failed ({e})")

    if len(all_reviews) < 10:
        warnings.append("⚠️ Very few reviews found. Insights may be limited.")

    return all_reviews, warnings
```

**Disambiguation UI in `app.py`:**
- When multiple app candidates are returned, show them in a `st.selectbox` with app icon, name, and developer
- Store selected `app_id` per source in `st.session_state.selected_apps`

### 3.3 Per-Scraper Field Mapping

| Source Field | `RawReview` Field | Notes |
|---|---|---|
| **Play Store** `content` | `text` | |
| **Play Store** `score` | `rating` | 1–5 integer |
| **Play Store** `at` | `date` | datetime → date |
| **Play Store** `reviewId` | `id` | Prefixed with `playstore:` |
| **App Store** `review` | `text` | |
| **App Store** `rating` | `rating` | 1–5 integer |
| **App Store** `date` | `date` | |
| **App Store** `id` | `id` | Prefixed with `appstore:` |
| **Reddit** `body` | `text` | Post `selftext` or comment `body` |
| **Reddit** `score` | `thumbs_up` | Upvote count |
| **Reddit** `created_utc` | `date` | Unix timestamp → date |
| **Reddit** `id` | `id` | Prefixed with `reddit:` |
| **Reddit** `subreddit.display_name` | `subreddit` | |
| **Reddit** `permalink` | `permalink` | Full URL |

### 3.4 Exit Criteria

- [ ] `PlayStoreScraper` can search for "WhatsApp" and return ≥1 `AppCandidate`
- [ ] `PlayStoreScraper` can scrape ≥100 reviews for a known app ID
- [ ] `AppStoreScraper` can search and scrape reviews similarly
- [ ] `RedditScraper` can find relevant posts/comments and filter by relevance
- [ ] `scrape_all()` runs all 3 scrapers in parallel and collects results
- [ ] Individual scraper failures produce warnings, not crashes
- [ ] Results are saved to SQLite via `DatabaseManager`
- [ ] `app.py` shows a search bar, progress indicator, and review count after scraping

---

## Phase 4: Processing Pipeline (Clean → Sentiment → Insights)

> **Goal:** Scraped reviews are cleaned, scored for sentiment, and processed through the LLM to produce Top 10 Pain Points and Pros.  
> **Duration:** ~1.5 days  
> **Dependencies:** Phase 3 complete

### 4.1 Tasks

| # | Task | File(s) | Details |
|---|---|---|---|
| 4.1.1 | Implement text cleaner | `processing/cleaner.py` | 6-step cleaning pipeline: strip HTML, remove URLs, normalize unicode, collapse whitespace, language filter, length filter |
| 4.1.2 | Implement sentiment scorer | `processing/sentiment.py` | TextBlob/VADER-based per-review scoring; output `Sentiment` enum + `float` score |
| 4.1.3 | Create prompt templates | `processing/prompts/` | `map_themes.py`, `reduce_themes.py` — string templates with `{placeholders}` for the map-reduce pattern |
| 4.1.4 | Implement Groq client wrapper | `processing/llm_client.py` (new) | `GroqClient` class with `chat()` and `chat_json()` methods, retry logic, token counting |
| 4.1.5 | Implement insight generator | `processing/insights.py` | Map-reduce pipeline: batch reviews → MAP (extract themes per batch) → REDUCE (merge + rank) → `ProcessedInsights` |
| 4.1.6 | Implement statistics computation | `processing/insights.py` | `compute_statistics()` — average rating, distribution, volume over time, sentiment by source (computed from `ProcessedReview` list, no LLM needed) |
| 4.1.7 | Wire processing into `app.py` | `app.py` | After scraping: clean → sentiment → insights pipeline with `st.status` progress updates |
| 4.1.8 | Cache insights in SQLite | `app.py` + `storage/db.py` | Save `ProcessedInsights` JSON to `INSIGHTS` table after generation |
| 4.1.9 | Test cleaning pipeline | `tests/test_cleaner.py` | Unit tests for each cleaning step |
| 4.1.10 | Test insight generation | `tests/test_insights.py` | Integration test: feed sample reviews → verify structured output |

### 4.2 Implementation Details

**`processing/cleaner.py` — Cleaning pipeline:**
```python
import re
import unicodedata
from langdetect import detect, LangDetectException

def clean_review(text: str) -> Optional[str]:
    """Apply all cleaning steps. Returns None if review should be dropped."""
    text = re.sub(r'<[^>]+>', '', text)              # Strip HTML
    text = re.sub(r'https?://\S+', '', text)         # Remove URLs
    text = unicodedata.normalize('NFC', text)        # Normalize unicode
    text = re.sub(r'\s+', ' ', text).strip()         # Collapse whitespace
    
    if len(text) < 10:
        return None
    
    try:
        if detect(text) != 'en':
            return None
    except LangDetectException:
        pass  # Keep review if detection fails
    
    return text
```

**Map-Reduce insight generation — key design decisions:**

1. **Batch size:** ~50 reviews per MAP batch (fits within Groq's context window with prompt overhead)
2. **JSON mode:** Use Groq's `response_format={"type": "json_object"}` for reliable structured output
3. **Parallel MAP calls:** Use `ThreadPoolExecutor(max_workers=5)` to run MAP batches concurrently against Groq
4. **Single REDUCE call:** Merge all intermediate themes in one LLM call; if too large, do a hierarchical reduce

**`processing/insights.py` — Map-Reduce flow:**
```python
class InsightGenerator:
    def __init__(self, llm_client: GroqClient, config: AppConfig):
        self.llm = llm_client
        self.batch_size = config.batch_size_for_map

    def generate(self, reviews: List[ProcessedReview]) -> ProcessedInsights:
        # 1. Compute statistics (no LLM needed)
        stats = self._compute_statistics(reviews)
        
        # 2. MAP phase: extract themes from batches
        batches = self._create_batches(reviews, self.batch_size)
        intermediate_themes = self._map_phase(batches)
        
        # 3. REDUCE phase: merge and rank themes
        final_themes = self._reduce_phase(intermediate_themes)
        
        # 4. Assemble ProcessedInsights
        return ProcessedInsights(
            pain_points=final_themes["pain_points"],
            pros=final_themes["pros"],
            **stats
        )
```

**Statistics computation (no LLM needed):**
```python
def _compute_statistics(self, reviews: List[ProcessedReview]) -> dict:
    """Pure Python computation — no API calls."""
    rated = [r for r in reviews if r.rating is not None]
    return {
        "total_reviews": len(reviews),
        "source_counts": Counter(r.source.value for r in reviews),
        "average_rating": mean(r.rating for r in rated) if rated else 0,
        "rating_distribution": Counter(r.rating for r in rated),
        "volume_over_time": self._group_by_month(reviews),
        "sentiment_by_source": self._sentiment_breakdown(reviews),
    }
```

### 4.3 Prompt Templates

**MAP Prompt (`processing/prompts/map_themes.py`):**
```python
MAP_SYSTEM_PROMPT = """You are a product analyst. Extract structured themes from user reviews.
Return valid JSON with exactly this structure:
{
  "pain_points": [{"theme": "...", "frequency": N, "severity": 1-5, "quote": "..."}],
  "pros": [{"theme": "...", "frequency": N, "intensity": 1-5, "quote": "..."}]
}"""

MAP_USER_PROMPT = """Analyze these {count} reviews for {product_name}.
Identify all pain points and pros. Be specific — avoid generic themes.

Reviews:
{reviews_text}"""
```

**REDUCE Prompt (`processing/prompts/reduce_themes.py`):**
```python
REDUCE_SYSTEM_PROMPT = """You are a product analyst merging theme analyses.
Combine duplicate themes, sum frequencies, keep the best quote for each.
Return the final Top 10 Pain Points and Top 10 Pros, ranked by frequency × severity/intensity.
Return valid JSON matching the same structure."""

REDUCE_USER_PROMPT = """Merge these intermediate theme extractions from {batch_count} batches 
of reviews for {product_name}:

{intermediate_results}"""
```

### 4.4 Exit Criteria

- [ ] `clean_review()` correctly handles all 6 cleaning steps
- [ ] Non-English reviews are filtered out
- [ ] Sentiment scorer assigns correct polarity for obvious cases ("love this app" → positive, "terrible crashes" → negative)
- [ ] Groq client successfully makes API calls with retry on rate limits
- [ ] MAP phase extracts themes from a batch of reviews as structured JSON
- [ ] REDUCE phase merges multiple MAP outputs into final Top 10 lists
- [ ] `ProcessedInsights` object contains all required fields (stats + themes)
- [ ] Full pipeline (clean → sentiment → insights) completes in <3 minutes for 500 reviews
- [ ] Results are cached in SQLite; second run for same product loads from cache instantly

---

## Phase 5: RAG & Q&A Engine

> **Goal:** Reviews are embedded in a vector store, and users can ask natural-language questions that are answered with cited review snippets.  
> **Duration:** ~1 day  
> **Dependencies:** Phase 4 complete

### 5.1 Tasks

| # | Task | File(s) | Details |
|---|---|---|---|
| 5.1.1 | Implement sentence embedder | `rag/embedder.py` | Load `all-MiniLM-L6-v2` via `sentence-transformers`; batch encode with configurable batch size; handle long reviews (split at 512 tokens) |
| 5.1.2 | Implement ChromaDB vector store | `rag/vectorstore.py` | `ChromaVectorStore` implementing the `VectorStore` protocol; `add()`, `query()`, `delete_collection()`, `count()` |
| 5.1.3 | Implement Q&A pipeline | `rag/qa.py` | `QAEngine.answer_question()`: embed query → retrieve top-k → filter by similarity → build grounded prompt → call Groq → return `QAResponse` with citations |
| 5.1.4 | Create Q&A prompt template | `processing/prompts/qa_answer.py` | System prompt enforcing grounded answers + citation requirement |
| 5.1.5 | Implement indexing orchestration | `rag/__init__.py` | `index_reviews(reviews, product_name)` — embeds and stores all reviews; tracks indexing state |
| 5.1.6 | Add lazy indexing trigger | `app.py` | Embed reviews only when user opens the chat section (not during initial pipeline) to save time on the critical path |
| 5.1.7 | Test retrieval quality | `tests/test_rag.py` | Feed known reviews, ask a targeted question, verify the correct reviews are retrieved |

### 5.2 Implementation Details

**`rag/embedder.py` — Embedding pipeline:**
```python
from sentence_transformers import SentenceTransformer

class ReviewEmbedder:
    def __init__(self, model_name: str = "all-MiniLM-L6-v2"):
        self.model = SentenceTransformer(model_name)
    
    def encode_batch(self, texts: List[str], batch_size: int = 64) -> np.ndarray:
        """Encode texts in batches. Returns (N, 384) array."""
        return self.model.encode(texts, batch_size=batch_size, show_progress_bar=True)
    
    def encode_query(self, query: str) -> np.ndarray:
        """Encode a single query string."""
        return self.model.encode([query])[0]
```

**`rag/vectorstore.py` — ChromaDB wrapper:**
```python
import chromadb

class ChromaVectorStore:
    def __init__(self, persist_dir: str):
        self.client = chromadb.PersistentClient(path=persist_dir)
    
    def get_or_create_collection(self, name: str):
        return self.client.get_or_create_collection(
            name=name,
            metadata={"hnsw:space": "cosine"}
        )
    
    def add(self, collection_name: str, documents: List[str], 
            metadatas: List[dict], ids: List[str]):
        collection = self.get_or_create_collection(collection_name)
        # ChromaDB handles embedding internally if configured, 
        # or we pass pre-computed embeddings
        collection.add(documents=documents, metadatas=metadatas, ids=ids)
    
    def query(self, collection_name: str, query_text: str, 
              n_results: int = 10) -> dict:
        collection = self.get_or_create_collection(collection_name)
        return collection.query(query_texts=[query_text], n_results=n_results)
```

**`rag/qa.py` — Q&A pipeline:**
```python
class QAEngine:
    def __init__(self, vectorstore: ChromaVectorStore, 
                 llm_client: GroqClient, config: AppConfig):
        self.vs = vectorstore
        self.llm = llm_client
        self.config = config

    def answer_question(self, question: str, product_name: str) -> QAResponse:
        # 1. Retrieve relevant reviews
        results = self.vs.query(
            collection_name=f"reviews_{self._slugify(product_name)}",
            query_text=question,
            n_results=self.config.rag_top_k
        )
        
        # 2. Filter by similarity threshold
        relevant = self._filter_by_similarity(results, self.config.rag_min_similarity)
        
        # 3. Handle insufficient context
        if not relevant:
            return QAResponse(
                answer="I don't have enough review data to answer this question.",
                sources=[], confidence=0.0, query=question
            )
        
        # 4. Build grounded prompt and call LLM
        prompt = self._build_prompt(question, relevant, product_name)
        answer = self.llm.chat(QA_SYSTEM_PROMPT, prompt)
        
        # 5. Return with citations
        return QAResponse(
            answer=answer,
            sources=relevant[:3],
            confidence=max(r["score"] for r in relevant),
            query=question
        )
```

### 5.3 Embedding Decision: Lazy vs. Eager

| Strategy | Pros | Cons |
|---|---|---|
| **Eager** (embed during pipeline) | Chat ready immediately | Adds 10–20s to initial pipeline time |
| **Lazy** (embed on first chat query) | Faster initial dashboard load | First chat query takes 10–20s extra |

**Chosen: Lazy** — Most users will look at the dashboard first. Embedding happens in the background when the chat section renders, with a progress spinner.

### 5.4 Exit Criteria

- [ ] `ReviewEmbedder` loads the model and encodes a batch of 100 reviews in <5 seconds
- [ ] `ChromaVectorStore` persists data to disk and survives app restarts
- [ ] `QAEngine.answer_question()` retrieves relevant reviews for a targeted question
- [ ] Answers include 1–2 cited review snippets from the retrieved results
- [ ] When no relevant reviews are found, a clear "insufficient data" message is returned
- [ ] Indexing state is tracked in session state to avoid re-indexing on every Streamlit rerun

---

## Phase 6: Dashboard UI & Chat Interface

> **Goal:** A polished, single-page Streamlit dashboard with all visualizations, insight cards, and an integrated chat interface.  
> **Duration:** ~1 day  
> **Dependencies:** Phase 5 complete

### 6.1 Tasks

| # | Task | File(s) | Details |
|---|---|---|---|
| 6.1.1 | Implement product search bar | `ui/dashboard.py` | `st.text_input` with search button; disambiguation `st.selectbox` if multiple candidates |
| 6.1.2 | Implement product header section | `ui/dashboard.py` | Product icon (from `AppCandidate.icon_url`), name, overall rating (large star display), total review count |
| 6.1.3 | Implement rating distribution chart | `ui/dashboard.py` | Plotly horizontal bar chart (5→1 stars); use branded colors |
| 6.1.4 | Implement review volume trend chart | `ui/dashboard.py` | Plotly line chart grouped by month; color-coded by source |
| 6.1.5 | Implement source breakdown | `ui/dashboard.py` | Plotly pie/donut chart or metric cards showing per-source count |
| 6.1.6 | Implement sentiment comparison chart | `ui/dashboard.py` | Plotly grouped bar chart: positive/neutral/negative per source |
| 6.1.7 | Implement Pain Points display | `ui/dashboard.py` | Ranked list with expandable cards: theme, frequency badge, severity indicator, quoted snippet, source tags |
| 6.1.8 | Implement Pros display | `ui/dashboard.py` | Same layout as pain points, but with positive styling |
| 6.1.9 | Implement chat interface | `ui/chat.py` | `st.chat_input` + `st.chat_message` loop; session state for history; lazy RAG indexing trigger |
| 6.1.10 | Implement pipeline progress UI | `ui/dashboard.py` | `st.status` with expandable steps: "Scraping Play Store...", "Cleaning reviews...", "Generating insights..." |
| 6.1.11 | Implement warning/error display | `ui/dashboard.py` | Show scraper warnings as `st.warning` cards (e.g., "Reddit: skipped — no credentials") |
| 6.1.12 | Wire all components in `app.py` | `app.py` | Orchestrate: search → scrape → process → render dashboard → chat |

### 6.2 Layout Specification

```python
# app.py layout structure
st.title("🔍 Product Review Intelligence")

# --- Search Section ---
col1, col2 = st.columns([4, 1])
with col1:
    product_name = st.text_input("Enter product name", placeholder="e.g., Zomato, ChatGPT, Notion")
with col2:
    search_clicked = st.button("🔍 Analyze", type="primary", use_container_width=True)

# --- Pipeline Progress (shown during processing) ---
if processing:
    with st.status("Analyzing reviews...", expanded=True) as status:
        st.write("🔎 Searching for product...")
        st.write("📥 Scraping reviews (3 sources)...")
        st.write("🧹 Cleaning and processing...")
        st.write("🤖 Generating insights...")

# --- Dashboard (shown when insights are ready) ---
if insights_ready:
    # Product Header
    col1, col2, col3 = st.columns([1, 3, 2])
    
    # Charts Row
    col1, col2 = st.columns(2)
    with col1:
        st.plotly_chart(rating_distribution_chart)
    with col2:
        st.plotly_chart(volume_trend_chart)
    
    # Insights Row
    col1, col2 = st.columns(2)
    with col1:
        st.subheader("🔴 Top 10 Pain Points")
        for pain in insights.pain_points:
            with st.expander(f"{pain.rank}. {pain.theme} ({pain.frequency}×)"):
                st.markdown(f"> \"{pain.representative_quote}\"")
    with col2:
        st.subheader("🟢 Top 10 Pros")
        for pro in insights.pros:
            with st.expander(f"{pro.rank}. {pro.theme} ({pro.frequency}×)"):
                st.markdown(f"> \"{pro.representative_quote}\"")
    
    # Chat Section
    st.divider()
    st.subheader("💬 Ask a Question About Reviews")
    # ... chat interface from ui/chat.py
```

### 6.3 Chart Styling Guidelines

| Element | Style |
|---|---|
| **Color palette** | Play Store → `#34A853`, App Store → `#007AFF`, Reddit → `#FF4500` |
| **Chart background** | Transparent (inherits Streamlit theme) |
| **Font** | Plotly default (Inter if available) |
| **Positive sentiment** | `#22C55E` (green) |
| **Neutral sentiment** | `#94A3B8` (slate) |
| **Negative sentiment** | `#EF4444` (red) |
| **Rating stars** | `#FBBF24` (amber) |

### 6.4 Session State Management

```python
# Full session state initialization
def init_session_state():
    defaults = {
        "product_name": "",
        "product_candidates": [],
        "selected_apps": {},
        "pipeline_status": "idle",       # idle | scraping | processing | ready | error
        "pipeline_warnings": [],
        "pipeline_progress": 0.0,
        "raw_reviews": [],
        "processed_insights": None,
        "messages": [],                   # Chat history
        "qa_engine_ready": False,         # Whether embeddings are indexed
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value
```

### 6.5 Exit Criteria

- [ ] Search bar accepts product name and triggers the full pipeline
- [ ] Progress UI shows real-time status during scraping and processing
- [ ] Product header displays icon, name, and average rating
- [ ] Rating distribution chart renders correctly with 5 bars
- [ ] Volume trend chart shows monthly review counts with source color-coding
- [ ] Top 10 Pain Points are displayed as expandable cards with quotes
- [ ] Top 10 Pros are displayed similarly
- [ ] Chat interface accepts questions and returns grounded answers with citations
- [ ] Scraper warnings are displayed as non-blocking info messages
- [ ] Dashboard renders correctly on both wide and narrow viewports
- [ ] Second search for the same product loads from cache (< 2 seconds)

---

## Phase 7: Export, Polish & Deployment

> **Goal:** PDF/CSV export works, edge cases are handled, README is written, and the app is deployable to Streamlit Community Cloud.  
> **Duration:** ~1 day  
> **Dependencies:** Phase 6 complete

### 7.1 Tasks

| # | Task | File(s) | Details |
|---|---|---|---|
| 7.1.1 | Implement CSV export | `export/exporter.py` | Two CSVs: (a) all reviews with fields, (b) insights summary. Download via `st.download_button` |
| 7.1.2 | Implement PDF export | `export/exporter.py` | Structured report using `fpdf2`: header, stats, pain points, pros. Download via `st.download_button` |
| 7.1.3 | Add export buttons to dashboard | `ui/dashboard.py` | Side-by-side download buttons at bottom of dashboard |
| 7.1.4 | Handle edge cases | Multiple files | No reviews found → clear message; single source only → adjust stats; very long reviews → truncation in display |
| 7.1.5 | Add "Analyze Another Product" reset | `app.py` | Button to clear session state and start over |
| 7.1.6 | Streamlit theme configuration | `.streamlit/config.toml` | Dark mode default, accent colors, font settings |
| 7.1.7 | Add error boundary | `app.py` | Top-level try/except with user-friendly error display and "Retry" button |
| 7.1.8 | Write README | `README.md` | Setup instructions, required API keys, local run guide, Streamlit Cloud deployment guide, screenshots |
| 7.1.9 | Create `secrets.toml.example` | `secrets.toml.example` | Template for Streamlit Cloud deployment |
| 7.1.10 | End-to-end testing | — | Test full flow with 3 different products: one popular (WhatsApp), one medium (Notion), one niche |
| 7.1.11 | Performance validation | — | Verify full pipeline completes within 2–5 minute target for ~500 reviews |
| 7.1.12 | Deploy to Streamlit Cloud | — | Push to GitHub, connect to Streamlit Cloud, configure secrets, verify deployment |

### 7.2 Implementation Details

**`export/exporter.py` — CSV export:**
```python
import csv
import io

def export_reviews_csv(reviews: List[ProcessedReview]) -> str:
    """Export all reviews as CSV string."""
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=[
        "id", "source", "text", "rating", "date", "sentiment", 
        "sentiment_score", "username", "app_version", "subreddit"
    ])
    writer.writeheader()
    for review in reviews:
        writer.writerow(review.__dict__)
    return output.getvalue()

def export_insights_csv(insights: ProcessedInsights) -> str:
    """Export pain points and pros as CSV string."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Type", "Rank", "Theme", "Frequency", "Severity", "Quote"])
    for p in insights.pain_points:
        writer.writerow(["Pain Point", p.rank, p.theme, p.frequency, p.severity, p.representative_quote])
    for p in insights.pros:
        writer.writerow(["Pro", p.rank, p.theme, p.frequency, p.severity, p.representative_quote])
    return output.getvalue()
```

**`export/exporter.py` — PDF export:**
```python
from fpdf import FPDF

def export_pdf(insights: ProcessedInsights) -> bytes:
    pdf = FPDF()
    pdf.add_page()
    
    # Title
    pdf.set_font("Helvetica", "B", 20)
    pdf.cell(0, 15, f"Review Intelligence: {insights.product_name}", ln=True)
    
    # Stats
    pdf.set_font("Helvetica", "", 12)
    pdf.cell(0, 8, f"Reviews Analyzed: {insights.total_reviews}", ln=True)
    pdf.cell(0, 8, f"Average Rating: {insights.average_rating:.1f} / 5.0", ln=True)
    
    # Pain Points
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 12, "Top 10 Pain Points", ln=True)
    pdf.set_font("Helvetica", "", 11)
    for p in insights.pain_points:
        pdf.multi_cell(0, 7, f"{p.rank}. {p.theme} ({p.frequency}x)")
        pdf.set_font("Helvetica", "I", 10)
        pdf.multi_cell(0, 6, f'   "{p.representative_quote}"')
        pdf.set_font("Helvetica", "", 11)
    
    # Pros (same pattern)
    ...
    
    return pdf.output()
```

### 7.3 README Structure

```markdown
# 🔍 Product Review Intelligence Tool

## What It Does
[1-paragraph description]

## Screenshots
[Dashboard screenshot, Chat screenshot]

## Quick Start

### Prerequisites
- Python 3.10+
- Groq API key (free at console.groq.com)
- Reddit API credentials (optional, for Reddit reviews)

### Setup
1. Clone the repo
2. Create virtual environment
3. Install dependencies
4. Configure API keys
5. Run `streamlit run app.py`

### Getting API Keys
- **Groq:** [step-by-step]
- **Reddit:** [step-by-step]

## Deploy to Streamlit Cloud
[Step-by-step deployment guide]

## Architecture
[Link to architecture.md]

## License
MIT
```

### 7.4 End-to-End Test Matrix

| Test Product | Expected Sources | Expected Reviews | Key Validation |
|---|---|---|---|
| **WhatsApp** | All 3 | 500+ | All charts populated; pain points are specific |
| **Notion** | Play Store + App Store | 300+ | Reddit may be sparse; graceful degradation |
| **A niche app** | 1–2 sources | 50–100 | "Few reviews" warning; insights still generate |
| **Nonexistent product** | 0 | 0 | "No reviews found" message; no crash |

### 7.5 Exit Criteria

- [ ] CSV export downloads a valid file with all review fields
- [ ] CSV insights export includes all pain points and pros
- [ ] PDF export generates a readable, well-formatted report
- [ ] "Analyze Another Product" button clears state and resets the UI
- [ ] Error boundary catches unexpected failures and shows a retry option
- [ ] README is complete with setup instructions and API key guides
- [ ] App deploys to Streamlit Community Cloud and works with secrets configured
- [ ] All 4 test products from the test matrix produce expected results
- [ ] Full pipeline completes within 2–5 minutes for ~500 reviews

---

## Risk Register

> *See [edge-case.md](file:///d:/3.%20Career/Product%20Management/IDE/Review%20Scraper/edge-case.md) for the complete list of 28 corner scenarios, failure modes, and mitigation strategies.*

| # | Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|---|
| R1 | `google-play-scraper` breaks due to Play Store changes | Medium | High | Pin library version; add try/catch; scraping is behind an interface so a replacement library can be swapped in |
| R2 | Reddit API rate limits hit during heavy scraping | Low | Medium | PRAW handles throttling; limit to 200 comments per product; cache results |
| R3 | Groq API rate limits hit during MAP phase | Medium | High | Limit concurrent MAP calls to 3; implement exponential backoff; cache insights |
| R4 | `sentence-transformers` model too large for Streamlit Cloud (1GB limit) | Medium | High | `all-MiniLM-L6-v2` is ~80MB — fits within budget; monitor total memory with ChromaDB |
| R5 | LLM generates generic insights ("app is bad") | Medium | Medium | Prompt engineering with explicit "be specific" instructions; include example outputs in prompts; validate output quality in REDUCE phase |
| R6 | ChromaDB persistence fails on Streamlit Cloud | High | Medium | Streamlit Cloud has no persistent filesystem; use `st.cache_resource` for in-memory persistence during session; document this limitation |
| R7 | Non-English reviews dominate for certain products | Low | Low | Language filter in cleaner; document that v1 supports English only |
| R8 | Prompt injection within review text or user Q&A | Medium | High | Enclose review text in XML delimiters (`<review_text>`); scope Q&A to `<user_question>` block |
| R9 | ChromaDB invalid collection name crash | Medium | Medium | Enforce strict slugification (`reviews_slug`, regex `^[a-z0-9_-]+$`, 3-63 char length) |
| R10 | Non-ASCII PDF export crash (`fpdf2`) | Low | Low | Replace non-Latin-1 characters with Unicode equivalents or sanitize before PDF stream generation |

---

## Dependencies Between Phases

```mermaid
flowchart LR
    P1["Phase 1\nScaffolding"] --> P2["Phase 2\nStorage"]
    P2 --> P3["Phase 3\nScrapers"]
    P3 --> P4["Phase 4\nProcessing"]
    P4 --> P5["Phase 5\nRAG"]
    P5 --> P6["Phase 6\nDashboard"]
    P6 --> P7["Phase 7\nPolish"]

    style P1 fill:#6366f1,color:white
    style P2 fill:#8b5cf6,color:white
    style P3 fill:#a855f7,color:white
    style P4 fill:#d946ef,color:white
    style P5 fill:#ec4899,color:white
    style P6 fill:#f43f5e,color:white
    style P7 fill:#f97316,color:white
```

### What's Demoable After Each Phase

| Phase | Demo |
|---|---|
| **1** | `streamlit run app.py` → blank page with title |
| **2** | SQLite DB auto-creates; unit tests pass |
| **3** | Enter "WhatsApp" → scrapes reviews from 3 sources → shows review count |
| **4** | Same as above, but now shows Top 10 Pain Points & Pros |
| **5** | Ask "What do users say about pricing?" → get a grounded answer |
| **6** | Full polished dashboard with charts, cards, and chat |
| **7** | Export PDF/CSV; deploy to cloud; handle edge cases |

---

## Appendix: File Creation Order

A precise, ordered list of every file to create, grouped by phase:

### Phase 1
1. `requirements.txt`
2. `.gitignore`
3. `.env.example`
4. `.streamlit/config.toml`
5. `config.py`
6. `app.py`
7. All `__init__.py` files (scrapers, processing, rag, ui, storage, export)

### Phase 2
8. `models.py`
9. `storage/db.py`
10. `tests/test_storage.py`

### Phase 3
11. `scrapers/base.py`
12. `scrapers/playstore.py`
13. `scrapers/appstore.py`
14. `scrapers/reddit.py`
15. `scrapers/orchestrator.py`
16. Update `scrapers/__init__.py` (registry)
17. Update `app.py` (search + scrape flow)
18. `tests/test_scrapers.py`

### Phase 4
19. `processing/cleaner.py`
20. `processing/sentiment.py`
21. `processing/prompts/__init__.py`
22. `processing/prompts/map_themes.py`
23. `processing/prompts/reduce_themes.py`
24. `processing/llm_client.py`
25. `processing/insights.py`
26. Update `app.py` (processing pipeline)
27. `tests/test_cleaner.py`
28. `tests/test_insights.py`

### Phase 5
29. `rag/embedder.py`
30. `rag/vectorstore.py`
31. `processing/prompts/qa_answer.py`
32. `rag/qa.py`
33. Update `rag/__init__.py` (indexing orchestration)
34. `tests/test_rag.py`

### Phase 6
35. `ui/dashboard.py`
36. `ui/chat.py`
37. Update `app.py` (full dashboard + chat)

### Phase 7
38. `export/exporter.py`
39. Update `ui/dashboard.py` (export buttons)
40. `README.md`
41. `secrets.toml.example`
42. Update `app.py` (error boundary, reset button)

**Total files: ~42** (including tests and config files)
