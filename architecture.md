# Architecture Document: AI-Powered Product Review Intelligence Tool

> **Version:** 1.0  
> **Last Updated:** 2026-08-12  
> **Status:** Draft — v1 Streamlit Monolith  

---

## Table of Contents

1. [System Overview](#1-system-overview)
2. [Architecture Principles](#2-architecture-principles)
3. [High-Level Architecture](#3-high-level-architecture)
4. [Component Deep Dives](#4-component-deep-dives)
5. [Data Models & Schema Design](#5-data-models--schema-design)
6. [Sequence Diagrams](#6-sequence-diagrams)
7. [Data Storage Architecture](#7-data-storage-architecture)
8. [LLM Integration Architecture](#8-llm-integration-architecture)
9. [RAG Pipeline Architecture](#9-rag-pipeline-architecture)
10. [Error Handling & Resilience](#10-error-handling--resilience)
11. [Configuration & Secrets Management](#11-configuration--secrets-management)
12. [Deployment Architecture](#12-deployment-architecture)
13. [Performance Budget](#13-performance-budget)
14. [Security Considerations](#14-security-considerations)
15. [Extensibility & Plugin Points](#15-extensibility--plugin-points)
16. [Migration Path to v2](#16-migration-path-to-v2)

---

## 1. System Overview

The Review Intelligence Tool is a **single-process Streamlit application** that orchestrates a multi-stage data pipeline:

```
Product Name → Scrape → Clean → Analyze → Visualize → Query
```

It is designed as a **pipeline-centric** application where the UI is a thin layer over a data and LLM processing backbone. The architecture prioritises **modularity** (each pipeline stage is independently replaceable), **cacheability** (every expensive operation is cached), and **graceful degradation** (partial failures don't block the pipeline).

### System Boundary

```mermaid
C4Context
    title System Context Diagram

    Person(pm, "Product Manager", "Searches for a product and explores review insights")

    System(app, "Review Intelligence Tool", "Streamlit app that scrapes, analyzes, and surfaces product review insights")

    System_Ext(playstore, "Google Play Store", "Android app reviews")
    System_Ext(appstore, "Apple App Store", "iOS app reviews")
    System_Ext(reddit, "Reddit", "Community discussions and opinions")
    System_Ext(groq, "Groq API", "LLM inference for summarization and Q&A")

    Rel(pm, app, "Enters product name, asks questions")
    Rel(app, playstore, "Scrapes reviews")
    Rel(app, appstore, "Scrapes reviews")
    Rel(app, reddit, "Fetches posts/comments via API")
    Rel(app, groq, "Sends prompts, receives completions")
```

---

## 2. Architecture Principles

| # | Principle | Rationale |
|---|---|---|
| **P1** | **Pipeline as first-class citizen** | Every operation (scrape, clean, embed, summarize) is a discrete, testable stage with defined inputs/outputs |
| **P2** | **Cache everything expensive** | Scraping and LLM calls are slow and rate-limited; SQLite caching prevents redundant work |
| **P3** | **Fail gracefully, never fatally** | If one scraper fails or a source has zero reviews, the pipeline continues with available data |
| **P4** | **Separate concerns by layer** | Scrapers know nothing about the UI; the UI knows nothing about scraping logic; both communicate through shared data models |
| **P5** | **Configuration over hardcoding** | All API keys, thresholds, and tunables live in environment variables or config files |
| **P6** | **Design for replacement** | Each module is behind an interface/protocol so individual components (e.g., swap ChromaDB for FAISS, or Groq for OpenAI) can be replaced without cascade changes |

---

## 3. High-Level Architecture

### 3.1 Layer Diagram

```mermaid
block-beta
    columns 1
    
    block:presentation["Presentation Layer"]
        columns 3
        dashboard["Dashboard UI\n(ui/dashboard.py)"]
        chat["Chat Interface\n(ui/chat.py)"]
        export_ui["Export Controls\n(export/exporter.py)"]
    end

    space

    block:orchestration["Orchestration Layer"]
        columns 1
        app_py["app.py — Streamlit Entry Point\nSession state management, page routing, pipeline orchestration"]
    end

    space

    block:processing["Processing Layer"]
        columns 4
        scrapers["Scrapers\n(scrapers/)"]
        cleaner["Text Cleaner\n(processing/cleaner.py)"]
        insights_mod["Insight Generator\n(processing/insights.py)"]
        rag_engine["RAG Engine\n(rag/)"]
    end

    space

    block:infra["Infrastructure Layer"]
        columns 3
        sqlite["SQLite\n(storage/db.py)"]
        vectordb["Vector Store\n(rag/vectorstore.py)"]
        config_mod["Config Manager\n(config.py)"]
    end

    space

    block:external["External Services"]
        columns 4
        gplay["Google Play\nStore"]
        astore["Apple App\nStore"]
        reddit_api["Reddit\nAPI"]
        groq_api["Groq\nAPI"]
    end
```

### 3.2 Dependency Flow

Dependencies flow strictly **downward**. No lower layer imports from a higher layer.

```
Presentation → Orchestration → Processing → Infrastructure → External Services
```

This ensures the processing and infrastructure layers can be extracted into a standalone Python package for v2 migration without touching any Streamlit code.

---

## 4. Component Deep Dives

### 4.1 Scraper Subsystem (`scrapers/`)

#### Design Pattern: Strategy + Registry

All scrapers implement a common abstract interface. A registry pattern allows the orchestrator to discover and invoke scrapers dynamically.

```mermaid
classDiagram
    class BaseScraper {
        <<abstract>>
        +source_name: str
        +search(product_name: str) List~AppCandidate~
        +scrape_reviews(app_id: str, count: int) List~RawReview~
        +is_available() bool
    }

    class PlayStoreScraper {
        +source_name = "playstore"
        +search(product_name)
        +scrape_reviews(app_id, count)
    }

    class AppStoreScraper {
        +source_name = "appstore"
        +search(product_name)
        +scrape_reviews(app_id, count)
    }

    class RedditScraper {
        +source_name = "reddit"
        +search(product_name)
        +scrape_reviews(subreddit, count)
    }

    class ScraperRegistry {
        -_scrapers: Dict~str, BaseScraper~
        +register(scraper: BaseScraper)
        +get_all() List~BaseScraper~
        +get(source_name: str) BaseScraper
    }

    BaseScraper <|-- PlayStoreScraper
    BaseScraper <|-- AppStoreScraper
    BaseScraper <|-- RedditScraper
    ScraperRegistry o-- BaseScraper
```

#### Scraper Contracts

| Method | Input | Output | Side Effects |
|---|---|---|---|
| `search()` | `product_name: str` | `List[AppCandidate]` — name, id, icon, description | Network call to source |
| `scrape_reviews()` | `app_id: str`, `count: int`, `since: Optional[date]` | `List[RawReview]` | Network call; respects rate limits |
| `is_available()` | — | `bool` | Checks if required credentials / dependencies exist |

#### Per-Scraper Details

**Play Store Scraper (`playstore.py`)**
- Library: `google-play-scraper` (Python)
- Search: `search(product_name, n_hits=5)` → returns app candidates with `appId`
- Reviews: `reviews(appId, count=500, sort=Sort.NEWEST)` → paginated fetch
- Fields captured: `reviewId`, `content`, `score`, `at`, `userName`, `appVersion`, `thumbsUpCount`
- Rate strategy: 1-second delay between pagination calls; max 3 retries with exponential backoff

**App Store Scraper (`appstore.py`)**
- Library: `app-store-scraper` (Python)
- Search: `AppStore(country="us").search(product_name)` → returns app candidates
- Reviews: Uses RSS feed endpoint or library's `review()` method; limited to ~500 most recent
- Fields captured: `id`, `review`, `rating`, `date`, `userName`, `version`
- Rate strategy: 2-second delay between page fetches; RSS feed has implicit rate limiting

**Reddit Scraper (`reddit.py`)**
- Library: PRAW (Python Reddit API Wrapper)
- Search: `subreddit("all").search(product_name, sort="relevance", limit=100)`
- Reviews: Extracts both post `selftext` and top-level comments from relevant threads
- Fields captured: `id`, `body`, `score`, `subreddit`, `created_utc`, `permalink`
- Relevance filter: Minimum 3 upvotes AND body length ≥ 50 characters
- Rate strategy: PRAW handles OAuth rate limiting internally (60 req/min)

---

### 4.2 Processing Pipeline (`processing/`)

The processing pipeline transforms raw scraped data into structured, query-ready insights.

```mermaid
flowchart LR
    subgraph Input
        RAW["List[RawReview]"]
    end

    subgraph "processing/cleaner.py"
        C1["Remove HTML/URLs"]
        C2["Normalize unicode"]
        C3["Strip excessive whitespace"]
        C4["Language detection filter"]
    end

    subgraph "processing/sentiment.py"
        S1["Per-review sentiment\n(positive/neutral/negative)"]
        S2["Sentiment score\n(float: -1.0 to 1.0)"]
    end

    subgraph "processing/insights.py"
        I1["Batch reviews into\nLLM-sized chunks"]
        I2["Extract themes via\nGroq LLM"]
        I3["Rank & deduplicate\npain points"]
        I4["Rank & deduplicate\npros"]
        I5["Compute aggregate\nstatistics"]
    end

    subgraph Output
        OUT["ProcessedInsights"]
    end

    RAW --> C1 --> C2 --> C3 --> C4
    C4 --> S1 --> S2
    S2 --> I1 --> I2 --> I3 --> I4 --> I5 --> OUT
```

#### Cleaning Rules (`cleaner.py`)

| Step | Operation | Example |
|---|---|---|
| 1 | Strip HTML tags | `<b>great</b>` → `great` |
| 2 | Remove URLs | `check http://example.com` → `check` |
| 3 | Normalize unicode | `café` (NFD) → `café` (NFC) |
| 4 | Collapse whitespace | `too   many   spaces` → `too many spaces` |
| 5 | Language filter | Drop reviews not in English (using `langdetect`) |
| 6 | Length filter | Drop reviews with < 10 characters after cleaning |

#### Sentiment Scoring (`sentiment.py`)

Two-tier approach:

1. **Fast local scoring** (default): Use a lightweight model or lexicon-based approach (e.g., VADER or `TextBlob`) for per-review sentiment to avoid Groq API calls on every review.
2. **LLM-refined scoring** (optional): For aggregate/theme-level sentiment, the Groq LLM provides more nuanced scoring during the insight extraction phase.

Output per review:
```python
{
    "sentiment": "positive" | "neutral" | "negative",
    "sentiment_score": 0.78  # float from -1.0 to 1.0
}
```

#### Insight Generation (`insights.py`)

This is the most LLM-intensive component. It uses a **map-reduce** pattern to handle review volumes that exceed a single LLM context window.

```mermaid
flowchart TD
    A["All cleaned reviews\n(500-1000)"] --> B["Batch into chunks\n(~50 reviews per chunk)"]
    B --> C["MAP: For each chunk,\nextract themes via Groq"]
    C --> D["Intermediate theme lists\n(one per chunk)"]
    D --> E["REDUCE: Merge & deduplicate\nthemes across chunks via Groq"]
    E --> F["Final ranked lists:\nTop 10 Pain Points\nTop 10 Pros"]
    F --> G["Store as ProcessedInsights JSON"]
```

**Map Prompt** (per chunk of ~50 reviews):
```
Given these product reviews, identify:
1. Key pain points (problems, complaints, frustrations)
2. Key pros (praised features, positive experiences)

For each, provide:
- Theme name (concise, specific)
- Frequency estimate (how many reviews mention this)
- Severity/intensity (1-5 scale)
- One representative verbatim quote

Reviews:
{batch_of_reviews}
```

**Reduce Prompt** (merging intermediate results):
```
Merge these theme lists from multiple review batches. 
Combine duplicates, sum frequencies, and return the final:
- Top 10 Pain Points (ranked by frequency × severity)
- Top 10 Pros (ranked by frequency × positive intensity)

Include one best representative quote for each.

Intermediate results:
{merged_intermediate_themes}
```

---

### 4.3 RAG Subsystem (`rag/`)

The RAG (Retrieval-Augmented Generation) subsystem powers the conversational Q&A interface.

```mermaid
flowchart TD
    subgraph "Index Phase (one-time per product)"
        A["Cleaned reviews"] --> B["Chunk into\nembedding-sized segments"]
        B --> C["Generate embeddings\n(all-MiniLM-L6-v2)"]
        C --> D["Store in\nChromaDB/FAISS"]
    end

    subgraph "Query Phase (per user question)"
        E["User question"] --> F["Embed question"]
        F --> G["Similarity search\n(top-k=10 chunks)"]
        G --> H["Re-rank by\nrelevance score"]
        H --> I["Build prompt with\nretrieved context"]
        I --> J["Groq LLM\ngenerates answer"]
        J --> K["Answer with\ncited snippets"]
    end

    D -.-> G
```

#### Embedding Strategy (`embedder.py`)

| Parameter | Value | Rationale |
|---|---|---|
| **Model** | `sentence-transformers/all-MiniLM-L6-v2` | 384-dim; fast; ~80MB; good quality for short text |
| **Chunk size** | 1 review = 1 chunk (typical: 50–300 tokens) | Reviews are naturally short; no splitting needed |
| **Long review handling** | Split at 512 tokens with 50-token overlap | Rare edge case for lengthy Reddit posts |
| **Batch size** | 64 reviews per embedding batch | Balances memory usage and throughput |

#### Vector Store (`vectorstore.py`)

```python
class VectorStore(Protocol):
    def add(self, documents: List[str], metadatas: List[dict], ids: List[str]) -> None: ...
    def query(self, query_text: str, n_results: int = 10) -> QueryResult: ...
    def delete_collection(self, name: str) -> None: ...
    def count(self) -> int: ...
```

**Default implementation:** ChromaDB (persistent, file-based)
- Collection name: `reviews_{product_name_slug}`
- Metadata stored per document: `source`, `rating`, `date`, `sentiment`, `review_id`
- Persistence directory: `./data/chroma/`

**Alternative:** FAISS (in-memory, serialized to disk)
- Better raw query speed for small datasets
- No metadata filtering (requires post-filtering in Python)

#### Query Pipeline (`qa.py`)

```python
def answer_question(question: str, product_name: str) -> QAResponse:
    # 1. Embed the question
    query_embedding = embedder.encode(question)
    
    # 2. Retrieve top-k relevant reviews
    results = vectorstore.query(query_text=question, n_results=10)
    
    # 3. Filter by minimum relevance threshold
    relevant = [r for r in results if r.score >= 0.3]
    
    # 4. Build grounded prompt
    prompt = build_qa_prompt(question, relevant, product_name)
    
    # 5. Call Groq LLM
    answer = groq_client.chat(prompt)
    
    # 6. Return answer + source citations
    return QAResponse(answer=answer, sources=relevant[:3])
```

**Q&A System Prompt:**
```
You are a product research assistant analyzing user reviews for {product_name}.
Answer the user's question based ONLY on the review excerpts provided below.
If the reviews don't contain enough information to answer, say so clearly.
Always cite 1-2 specific review snippets that support your answer.
Do not use your general knowledge — only the reviews provided.

--- Review Excerpts ---
{retrieved_reviews}

--- User Question ---
{question}
```

---

### 4.4 UI Layer (`ui/`)

#### Dashboard (`dashboard.py`)

The dashboard is a **single-page Streamlit layout** composed of the following sections:

```
┌──────────────────────────────────────────────────────────┐
│  🔍 Product Search Bar                                   │
│  [____Enter product name____]  [Search]                  │
├──────────────────────────────────────────────────────────┤
│  📊 Product Header                                       │
│  [Icon]  Product Name       ★ 4.2 avg (1,247 reviews)   │
├──────────────┬───────────────────────────────────────────┤
│  Rating      │  Review Volume Over Time                  │
│  Distribution│  ┌─────────────────────────────────┐      │
│  ████ 5★ 42% │  │  📈 Trend Line Chart             │      │
│  ███  4★ 28% │  │                                  │      │
│  ██   3★ 15% │  └─────────────────────────────────┘      │
│  █    2★  9% │                                           │
│  █    1★  6% │  Source Breakdown: PS: 500 | AS: 400 | R: │
├──────────────┴───────────────────────────────────────────┤
│  🔴 Top 10 Pain Points          │  🟢 Top 10 Pros        │
│  1. [Theme] — "quote..." (45x)  │  1. [Theme] — "q.." (  │
│  2. ...                         │  2. ...                 │
│  ...                            │  ...                    │
├──────────────────────────────────────────────────────────┤
│  💬 Ask a Question About Reviews                         │
│  [Chat history displayed here]                           │
│  [____Type your question____]                            │
├──────────────────────────────────────────────────────────┤
│  📥 Export: [Download PDF] [Download CSV]                 │
└──────────────────────────────────────────────────────────┘
```

#### Chart Components

| Chart | Library | Streamlit API | Data Source |
|---|---|---|---|
| Rating distribution (histogram) | Plotly `go.Bar` | `st.plotly_chart` | `ProcessedInsights.rating_distribution` |
| Review volume trend | Plotly `go.Scatter` | `st.plotly_chart` | `ProcessedInsights.volume_over_time` |
| Source breakdown | Plotly `go.Pie` | `st.plotly_chart` | `ProcessedInsights.source_counts` |
| Sentiment comparison | Plotly `go.Bar` (grouped) | `st.plotly_chart` | `ProcessedInsights.sentiment_by_source` |

#### Chat Interface (`chat.py`)

Uses Streamlit's native chat components:

```python
# Session state for chat history
if "messages" not in st.session_state:
    st.session_state.messages = []

# Display chat history
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# Handle new input
if prompt := st.chat_input("Ask about the reviews..."):
    st.session_state.messages.append({"role": "user", "content": prompt})
    response = qa_engine.answer_question(prompt, product_name)
    st.session_state.messages.append({"role": "assistant", "content": response.answer})
```

---

### 4.5 Storage Layer (`storage/`)

#### SQLite Schema (`db.py`)

```mermaid
erDiagram
    PRODUCTS {
        TEXT product_id PK "slug of product name"
        TEXT product_name
        TEXT icon_url
        TIMESTAMP created_at
        TIMESTAMP last_scraped_at
    }

    REVIEWS {
        TEXT review_id PK "source:original_id"
        TEXT product_id FK
        TEXT source "playstore | appstore | reddit"
        TEXT text
        INTEGER rating "nullable for reddit"
        TEXT date
        TEXT username
        TEXT app_version "nullable for reddit"
        INTEGER thumbs_up "nullable"
        TEXT subreddit "nullable, reddit only"
        TEXT permalink "nullable, reddit only"
        TEXT sentiment "positive | neutral | negative"
        REAL sentiment_score "-1.0 to 1.0"
        TIMESTAMP scraped_at
    }

    INSIGHTS {
        TEXT insight_id PK "product_id:timestamp"
        TEXT product_id FK
        TEXT insight_type "pain_points | pros | statistics"
        TEXT data_json "structured JSON blob"
        TIMESTAMP generated_at
        TEXT model_used "llama-3.3-70b etc."
        INTEGER review_count "number of reviews used"
    }

    SCRAPE_JOBS {
        TEXT job_id PK
        TEXT product_id FK
        TEXT status "pending | running | completed | failed"
        TEXT sources_json "which scrapers to run"
        INTEGER total_reviews
        TEXT error_message "nullable"
        TIMESTAMP started_at
        TIMESTAMP completed_at
    }

    PRODUCTS ||--o{ REVIEWS : "has"
    PRODUCTS ||--o{ INSIGHTS : "has"
    PRODUCTS ||--o{ SCRAPE_JOBS : "has"
```

#### Caching Strategy

```mermaid
flowchart TD
    A["User requests product"] --> B{"Product in cache?"}
    B -->|Yes| C{"Cache age < TTL?"}
    C -->|Yes| D["Load cached reviews\n& insights"]
    C -->|No| E["Re-scrape &\nreprocess"]
    B -->|No| E
    E --> F["Store in SQLite\n& vector store"]
    F --> D
    D --> G["Render dashboard"]
```

| Cache Type | TTL | Storage |
|---|---|---|
| Raw reviews | 24 hours (configurable) | SQLite `REVIEWS` table |
| Generated insights | 24 hours (configurable) | SQLite `INSIGHTS` table |
| Review embeddings | Until reviews change | ChromaDB persistent directory |
| Scrape job status | Permanent (log) | SQLite `SCRAPE_JOBS` table |

---

### 4.6 Export Subsystem (`export/`)

#### PDF Export (`exporter.py`)

Uses `fpdf2` or `reportlab` to generate a structured report:

```
┌──────────────────────────────────────┐
│  Product Review Intelligence Report  │
│  Product: {name}                     │
│  Generated: {date}                   │
│  Reviews analyzed: {count}           │
├──────────────────────────────────────┤
│  Overall Rating: ★ 4.2              │
│  Rating Distribution: [chart]        │
├──────────────────────────────────────┤
│  Top 10 Pain Points                  │
│  1. Theme — frequency — "quote"      │
│  ...                                 │
├──────────────────────────────────────┤
│  Top 10 Pros                         │
│  1. Theme — frequency — "quote"      │
│  ...                                 │
└──────────────────────────────────────┘
```

#### CSV Export

Flat export of reviews with all fields, plus a separate insights summary sheet. Downloaded via `st.download_button`.

---

## 5. Data Models & Schema Design

### 5.1 Core Data Models

```python
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional, List
from enum import Enum

class Source(Enum):
    PLAYSTORE = "playstore"
    APPSTORE = "appstore"
    REDDIT = "reddit"

class Sentiment(Enum):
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

@dataclass
class ProcessedReview:
    """A review after cleaning and sentiment analysis."""
    id: str
    source: Source
    text: str                              # Cleaned text
    original_text: str                     # Preserved original
    rating: Optional[int] = None
    date: Optional[date] = None
    sentiment: Sentiment = Sentiment.NEUTRAL
    sentiment_score: float = 0.0           # -1.0 to 1.0
    username: Optional[str] = None
    app_version: Optional[str] = None
    subreddit: Optional[str] = None
    permalink: Optional[str] = None

@dataclass
class ThemeItem:
    """A single pain point or pro identified from reviews."""
    rank: int
    theme: str                             # e.g., "Frequent crashes on Android 14"
    frequency: int                         # Approximate count of reviews mentioning this
    severity: int                          # 1-5 scale
    representative_quote: str              # Verbatim review excerpt
    source_breakdown: dict                 # {"playstore": 15, "reddit": 8, ...}

@dataclass
class ProcessedInsights:
    """Complete analysis output for a product."""
    product_name: str
    total_reviews: int
    source_counts: dict                    # {"playstore": 500, "appstore": 300, "reddit": 200}
    average_rating: float                  # Overall average (app stores only)
    rating_distribution: dict              # {1: 60, 2: 90, 3: 150, 4: 280, 5: 420}
    volume_over_time: List[dict]           # [{"date": "2026-01", "count": 45}, ...]
    sentiment_by_source: dict              # {"playstore": {"pos": 60, "neu": 25, "neg": 15}, ...}
    pain_points: List[ThemeItem]           # Top 10, sorted by rank
    pros: List[ThemeItem]                  # Top 10, sorted by rank
    generated_at: datetime = field(default_factory=datetime.utcnow)
    model_used: str = "llama-3.3-70b-versatile"

@dataclass
class QAResponse:
    """Response from the RAG Q&A pipeline."""
    answer: str
    sources: List[dict]                    # [{text, source, rating, date}, ...]
    confidence: float                      # 0.0 to 1.0
    query: str
```

---

## 6. Sequence Diagrams

### 6.1 Main Pipeline: Scrape → Analyze → Display

```mermaid
sequenceDiagram
    actor User
    participant App as app.py
    participant SR as ScraperRegistry
    participant PS as PlayStoreScraper
    participant AS as AppStoreScraper
    participant RS as RedditScraper
    participant DB as SQLite Cache
    participant CL as Cleaner
    participant SE as Sentiment
    participant IG as InsightGenerator
    participant EM as Embedder
    participant VS as VectorStore
    participant UI as Dashboard

    User->>App: Enter product name
    App->>DB: Check cache (product_id, TTL)
    
    alt Cache miss or stale
        App->>SR: scrape_all(product_name)
        
        par Parallel scraping
            SR->>PS: search(product_name)
            PS-->>SR: AppCandidate[]
            SR->>PS: scrape_reviews(app_id, 500)
            PS-->>SR: RawReview[]
        and
            SR->>AS: search(product_name)
            AS-->>SR: AppCandidate[]
            SR->>AS: scrape_reviews(app_id, 500)
            AS-->>SR: RawReview[]
        and
            SR->>RS: search(product_name)
            RS-->>SR: threads[]
            SR->>RS: scrape_reviews(subreddit, 200)
            RS-->>SR: RawReview[]
        end

        SR-->>App: All RawReview[]
        App->>DB: Store raw reviews
        
        App->>CL: clean(RawReview[])
        CL-->>App: CleanedReview[]
        
        App->>SE: score(CleanedReview[])
        SE-->>App: ProcessedReview[]
        
        App->>IG: generate_insights(ProcessedReview[])
        IG-->>App: ProcessedInsights
        App->>DB: Store insights
        
        App->>EM: embed(ProcessedReview[])
        EM->>VS: store(embeddings, metadata)
    end
    
    App->>DB: Load insights
    DB-->>App: ProcessedInsights
    App->>UI: render(ProcessedInsights)
    UI-->>User: Dashboard displayed
```

### 6.2 Q&A Query Flow

```mermaid
sequenceDiagram
    actor User
    participant Chat as Chat UI
    participant QA as qa.py
    participant EM as Embedder
    participant VS as VectorStore
    participant Groq as Groq API

    User->>Chat: "What do users say about pricing?"
    Chat->>QA: answer_question(question, product)
    QA->>EM: encode(question)
    EM-->>QA: query_embedding
    QA->>VS: query(embedding, n=10)
    VS-->>QA: relevant_reviews (with scores)
    QA->>QA: Filter by min_score ≥ 0.3
    QA->>QA: Build grounded prompt
    QA->>Groq: chat.completions.create(prompt)
    Groq-->>QA: LLM response
    QA->>QA: Extract answer + citations
    QA-->>Chat: QAResponse
    Chat-->>User: Answer with cited review snippets
```

### 6.3 Cache Hit Flow (Fast Path)

```mermaid
sequenceDiagram
    actor User
    participant App as app.py
    participant DB as SQLite Cache
    participant UI as Dashboard

    User->>App: Enter product name
    App->>DB: Check cache (product_id)
    DB-->>App: Cache hit (fresh)
    App->>DB: Load ProcessedInsights
    DB-->>App: ProcessedInsights JSON
    App->>UI: render(ProcessedInsights)
    UI-->>User: Dashboard displayed (< 2 seconds)
```

---

## 7. Data Storage Architecture

### 7.1 Storage Layout on Disk

```
./data/
├── reviews.db                  # SQLite database (all tables)
├── chroma/                     # ChromaDB persistent storage
│   └── reviews_{product_slug}/ # One collection per product
└── exports/                    # Generated PDF/CSV files (temp)
```

### 7.2 SQLite Indexing Strategy

```sql
-- Performance-critical queries
CREATE INDEX idx_reviews_product ON reviews(product_id);
CREATE INDEX idx_reviews_source ON reviews(product_id, source);
CREATE INDEX idx_reviews_date ON reviews(product_id, date);
CREATE INDEX idx_reviews_sentiment ON reviews(product_id, sentiment);
CREATE INDEX idx_insights_product ON insights(product_id, insight_type);
CREATE INDEX idx_jobs_product ON scrape_jobs(product_id, status);
```

### 7.3 Vector Store Indexing

| Parameter | Value |
|---|---|
| **Distance metric** | Cosine similarity |
| **Index type** (ChromaDB) | HNSW (default) |
| **ef_construction** | 200 (build quality) |
| **ef_search** | 50 (query quality) |
| **Collection per product** | Yes — enables clean deletion and isolation |

---

## 8. LLM Integration Architecture

### 8.1 Groq Client Wrapper

All LLM calls go through a centralized client wrapper that handles retries, token counting, and error handling.

```python
class GroqClient:
    def __init__(self, api_key: str, model: str = "llama-3.3-70b-versatile"):
        self.client = Groq(api_key=api_key)
        self.model = model
        self.max_retries = 3
        self.token_budget = 8192  # output token limit

    def chat(self, system_prompt: str, user_prompt: str, 
             temperature: float = 0.3, max_tokens: int = 4096) -> str:
        """Single LLM call with retry logic."""
        ...

    def chat_json(self, system_prompt: str, user_prompt: str) -> dict:
        """LLM call expecting structured JSON output."""
        ...
```

### 8.2 Token Budget Management

| Operation | Input Tokens (est.) | Output Tokens (est.) | Calls per product |
|---|---|---|---|
| Map: Theme extraction (per batch) | ~4,000 | ~1,500 | 10–20 batches |
| Reduce: Theme merging | ~8,000 | ~2,000 | 1 call |
| Q&A: Answer question | ~3,000 | ~500 | Per user query |

**Total estimated tokens per product analysis:** ~60,000–100,000 tokens (dominated by map phase).

### 8.3 Prompt Management

Prompts are stored as string templates in a dedicated module or constants file, not inline in business logic:

```
processing/
└── prompts/
    ├── __init__.py
    ├── map_themes.py         # MAP phase prompt template
    ├── reduce_themes.py      # REDUCE phase prompt template
    └── qa_answer.py          # Q&A system + user prompt templates
```

---

## 9. RAG Pipeline Architecture

### 9.1 Indexing Pipeline

```mermaid
flowchart LR
    A["ProcessedReview[]"] --> B["Filter: text length ≥ 10 chars"]
    B --> C{"Text > 512 tokens?"}
    C -->|Yes| D["Split with 50-token overlap"]
    C -->|No| E["Use as-is"]
    D --> F["Batch encode\n(64 per batch)"]
    E --> F
    F --> G["Upsert to ChromaDB\nwith metadata"]
```

### 9.2 Retrieval Configuration

| Parameter | Value | Tuning Notes |
|---|---|---|
| **Top-k retrieval** | 10 | Retrieve 10, re-rank, use top 5 in prompt |
| **Min similarity threshold** | 0.3 | Below this, reviews are considered irrelevant |
| **Metadata filters** | Optional: source, date range, sentiment | Enabled for source-specific questions |
| **Context window budget** | ~3,000 tokens for retrieved reviews | Leaves room for system prompt + answer |

### 9.3 Answer Quality Controls

1. **Grounding enforcement:** System prompt explicitly instructs the LLM to use only provided reviews
2. **Citation requirement:** Every answer must include 1–2 verbatim review snippets
3. **Uncertainty handling:** If retrieved reviews score below threshold, return "I don't have enough review data to answer this question" instead of hallucinating
4. **Source attribution:** Each cited snippet includes its source platform, rating, and date

---

## 10. Error Handling & Resilience

### 10.1 Error Hierarchy

```mermaid
flowchart TD
    A["Error occurs"] --> B{"Error type?"}
    
    B -->|Network / Rate Limit| C["RetryableError"]
    C --> D["Exponential backoff\n(1s, 2s, 4s, max 3 retries)"]
    D --> E{"Retry successful?"}
    E -->|Yes| F["Continue pipeline"]
    E -->|No| G["Log error, skip source"]
    
    B -->|Missing credentials| H["ConfigError"]
    H --> I["Skip source, show warning\nin UI"]
    
    B -->|No results found| J["EmptyResultError"]
    J --> K["Skip source, show info\nnote in UI"]
    
    B -->|LLM error| L["LLMError"]
    L --> M["Retry with backoff"]
    M --> N{"Retry successful?"}
    N -->|Yes| F
    N -->|No| O["Show error, offer\nmanual retry button"]
    
    B -->|Data parsing error| P["ParseError"]
    P --> Q["Log malformed review,\nskip individual record"]
```

### 10.2 Per-Scraper Failure Isolation

```python
async def scrape_all(product_name: str) -> Tuple[List[RawReview], List[str]]:
    """
    Returns (reviews, warnings).
    Individual scraper failures produce warnings, not exceptions.
    """
    all_reviews = []
    warnings = []
    
    for scraper in registry.get_all():
        try:
            if not scraper.is_available():
                warnings.append(f"{scraper.source_name}: skipped (missing credentials)")
                continue
            reviews = scraper.scrape_reviews(product_name, count=500)
            all_reviews.extend(reviews)
        except RetryableError as e:
            warnings.append(f"{scraper.source_name}: failed after retries ({e})")
        except Exception as e:
            warnings.append(f"{scraper.source_name}: unexpected error ({e})")
            logger.exception(f"Scraper {scraper.source_name} failed")
    
    return all_reviews, warnings
```

### 10.3 Minimum Viability Threshold

The pipeline requires **at least 10 reviews from at least 1 source** to generate meaningful insights. Below this threshold, the UI shows a message: *"Not enough reviews found to generate insights. Try a more popular product."*

### 10.4 Corner Scenarios & Resilience Mapping

Comprehensive corner scenarios and edge-case mitigations are detailed in [edge-case.md](file:///d:/3.%20Career/Product%20Management/IDE/Review%20Scraper/edge-case.md). Primary safeguards integrated into the system design include:

- **Input Sanitization**: Search strings sanitized into safe ChromaDB collection slugs (`^[a-z0-9_-]+$`).
- **Prompt Injection Defense**: Reviews delimited within `<review_text>` blocks; Q&A user input strictly scoped to `<user_question>`.
- **Concurrency & Rate Limit Protection**: MAP calls throttled to max 3 concurrent threads; SQLite WAL mode enabled to prevent DB lock contention.
- **Export Safety**: Non-ASCII string cleaning prior to PDF rendering (`fpdf2`).


## 11. Configuration & Secrets Management

### 11.1 Configuration Hierarchy

```mermaid
flowchart LR
    A["defaults in code"] --> B["config.py defaults"]
    B --> C[".env file"]
    C --> D["secrets.toml\n(Streamlit Cloud)"]
    D --> E["Environment\nvariables"]
    
    style E fill:#2d6,stroke:#333,color:white
```

Later sources override earlier ones. Environment variables always win.

### 11.2 Configuration Schema

```python
@dataclass
class AppConfig:
    # API Keys
    groq_api_key: str
    reddit_client_id: str
    reddit_client_secret: str
    reddit_user_agent: str = "review-scraper/1.0"
    
    # Scraping
    max_reviews_per_source: int = 500
    scrape_cache_ttl_hours: int = 24
    request_delay_seconds: float = 1.0
    max_retries: int = 3
    
    # LLM
    groq_model: str = "llama-3.3-70b-versatile"
    llm_temperature: float = 0.3
    llm_max_tokens: int = 4096
    batch_size_for_map: int = 50          # Reviews per MAP batch
    
    # RAG
    embedding_model: str = "all-MiniLM-L6-v2"
    embedding_batch_size: int = 64
    rag_top_k: int = 10
    rag_min_similarity: float = 0.3
    
    # Storage
    data_dir: str = "./data"
    sqlite_db_name: str = "reviews.db"
    chroma_dir: str = "./data/chroma"
    
    # UI
    log_level: str = "INFO"
```

---

## 12. Deployment Architecture

### 12.1 Local Development

```bash
# Setup
python -m venv venv
source venv/bin/activate  # or venv\Scripts\activate on Windows
pip install -r requirements.txt

# Configure
cp .env.example .env
# Edit .env with your API keys

# Run
streamlit run app.py
```

### 12.2 Streamlit Community Cloud

```mermaid
flowchart LR
    A["GitHub Repo"] --> B["Streamlit\nCommunity Cloud"]
    B --> C["Deployed App\n(https://app.streamlit.io/...)"]
    
    D["secrets.toml"] -.-> B
    E["requirements.txt"] -.-> B
```

**Deployment checklist:**
1. Push code to GitHub (public or private repo)
2. Connect repo to Streamlit Community Cloud
3. Set secrets in the Streamlit dashboard (maps to `st.secrets`)
4. Ensure `requirements.txt` includes all dependencies
5. Set Python version in `.streamlit/config.toml` if needed

**Cloud constraints:**
- 1 GB memory limit (affects large embedding models)
- No persistent filesystem (SQLite/ChromaDB data resets on reboot — consider using `st.cache_resource` to persist in memory for session duration)
- Single-worker process

### 12.3 File Structure for Deployment

```
review-scraper/
├── .streamlit/
│   └── config.toml             # Streamlit theme & server config
├── app.py
├── config.py
├── scrapers/
├── processing/
├── rag/
├── ui/
├── storage/
├── export/
├── requirements.txt
├── .env.example
├── secrets.toml.example
├── .gitignore
└── README.md
```

---

## 13. Performance Budget

### 13.1 Time Budget (Target: 2–5 minutes for ~1000 reviews)

| Phase | Estimated Time | Parallelizable |
|---|---|---|
| **Scraping** (3 sources × ~300 reviews) | 30–90 seconds | ✅ Yes (concurrent scrapers) |
| **Cleaning & sentiment** | 5–10 seconds | ✅ Yes (batch processing) |
| **Embedding** (1000 reviews) | 10–20 seconds | ⚠️ Partially (batch encode) |
| **LLM insight generation** (map-reduce) | 60–120 seconds | ⚠️ Map phase is parallelizable |
| **Vector store indexing** | 5–10 seconds | ❌ Sequential |
| **Dashboard rendering** | < 2 seconds | N/A |
| **Total** | **~2–4 minutes** | |

### 13.2 Memory Budget

| Component | Estimated Memory |
|---|---|
| Sentence transformer model | ~100 MB |
| ChromaDB (1000 reviews) | ~50 MB |
| Review data in memory | ~10 MB |
| Streamlit overhead | ~200 MB |
| **Total** | **~360 MB** |

### 13.3 Optimization Strategies

1. **Parallel scraping:** Use `concurrent.futures.ThreadPoolExecutor` to run all 3 scrapers simultaneously
2. **Streaming UI updates:** Use `st.status` and `st.progress` to show pipeline progress in real-time
3. **Lazy embedding:** Only embed reviews when the user first opens the chat interface, not during initial analysis
4. **LLM batching:** Run MAP phase with `ThreadPoolExecutor` (Groq supports concurrent requests)
5. **Cache-first:** Always check cache before initiating any expensive operation

---

## 14. Security Considerations

| Concern | Mitigation |
|---|---|
| **API key exposure** | Keys loaded from `.env` / `secrets.toml`; `.env` in `.gitignore`; never logged |
| **Prompt injection** | User questions are placed in a clearly delineated section of the prompt; system prompt is hardcoded |
| **PII in reviews** | Reviews displayed as-is (public data); no additional PII collection |
| **SQLite injection** | All DB queries use parameterized statements via Python's `sqlite3` module |
| **Dependency vulnerabilities** | Pin versions in `requirements.txt`; periodic `pip audit` |
| **Rate limit abuse** | Self-imposed throttling; no public-facing API endpoint in v1 |

---

## 15. Extensibility & Plugin Points

### 15.1 Adding a New Scraper

1. Create `scrapers/new_source.py`
2. Implement `BaseScraper` interface
3. Register in `scrapers/__init__.py`

```python
# scrapers/trustpilot.py
class TrustpilotScraper(BaseScraper):
    source_name = "trustpilot"
    
    def search(self, product_name: str) -> List[AppCandidate]:
        ...
    
    def scrape_reviews(self, app_id: str, count: int) -> List[RawReview]:
        ...
    
    def is_available(self) -> bool:
        return True  # No API key required
```

**Zero changes required in:** `processing/`, `rag/`, `ui/`, `storage/`.

### 15.2 Swapping the LLM Provider

Replace the Groq client wrapper in `config.py` and `processing/insights.py`:

| Swap | Change Required |
|---|---|
| Groq → OpenAI | Change client initialization + model name |
| Groq → Anthropic | Change client initialization + model name + response parsing |
| Groq → Local (Ollama) | Change base URL + model name |

All prompts remain identical — they are provider-agnostic.

### 15.3 Swapping the Vector Store

Implement the `VectorStore` protocol with a new backend:

| Swap | Change Required |
|---|---|
| ChromaDB → FAISS | New `FAISSVectorStore` class in `rag/vectorstore.py` |
| ChromaDB → Pinecone | New `PineconeVectorStore` + API key config |
| ChromaDB → Weaviate | New `WeaviateVectorStore` + connection config |

### 15.4 Adding New Insight Types

The `ProcessedInsights` model can be extended with new fields. The insight generator's reduce prompt can be expanded to extract additional categories (e.g., "Top 5 Feature Requests", "Competitor Mentions").

---

## 16. Migration Path to v2

### 16.1 Architecture Comparison

```mermaid
flowchart TB
    subgraph "v1: Streamlit Monolith"
        direction TB
        V1_UI["Streamlit UI"] --> V1_PIPE["Pipeline (in-process)"]
        V1_PIPE --> V1_DB["SQLite + ChromaDB (local files)"]
    end

    subgraph "v2: Split Stack"
        direction TB
        V2_UI["Next.js Frontend\n(Vercel)"] -->|REST/WebSocket| V2_API["FastAPI Backend\n(Railway)"]
        V2_API --> V2_QUEUE["Celery/RQ\nJob Queue"]
        V2_QUEUE --> V2_WORKERS["Worker Processes"]
        V2_WORKERS --> V2_DB["PostgreSQL"]
        V2_WORKERS --> V2_VDB["Pinecone/Weaviate"]
        V2_API --> V2_DB
        V2_API --> V2_VDB
    end
```

### 16.2 Migration Checklist

| Step | What Changes | What Stays |
|---|---|---|
| 1. Extract API layer | Add FastAPI routes wrapping existing pipeline functions | All `scrapers/`, `processing/`, `rag/` modules |
| 2. Replace SQLite | Swap `storage/db.py` with PostgreSQL (via SQLAlchemy) | Schema remains identical |
| 3. Add job queue | Wrap `scrape_all()` + `generate_insights()` as async Celery tasks | Core logic unchanged |
| 4. Build frontend | New Next.js app calling FastAPI endpoints | `ui/` modules retired |
| 5. Managed vector DB | Swap `rag/vectorstore.py` implementation | Embedding logic unchanged |
| 6. Deploy | Vercel (frontend) + Railway (API + workers) | Config management |

### 16.3 Code Changes Required per Module

| Module | v1 → v2 Changes |
|---|---|
| `scrapers/` | ✅ None |
| `processing/` | ✅ None |
| `rag/` | ⚠️ Swap vectorstore implementation |
| `storage/` | ⚠️ Swap SQLite → PostgreSQL |
| `ui/` | ❌ Replaced entirely by Next.js |
| `config.py` | ⚠️ Add database URL, Redis URL, etc. |
| `app.py` | ❌ Replaced by FastAPI `main.py` |
| `export/` | ✅ None (called from API instead of Streamlit) |

---

## Appendix A: Dependency List

```
# Core
streamlit>=1.35.0
python-dotenv>=1.0.0

# Scraping
google-play-scraper>=1.2.0
app-store-scraper>=0.3.5
praw>=7.7.0

# Processing
langdetect>=1.0.9
textblob>=0.18.0          # or vaderSentiment

# LLM
groq>=0.9.0

# RAG
sentence-transformers>=3.0.0
chromadb>=0.5.0

# Visualization
plotly>=5.22.0

# Export
fpdf2>=2.7.0              # PDF generation

# Utilities
tenacity>=8.0.0           # Retry/backoff decorator
```

---

## Appendix B: Streamlit Session State Map

```python
st.session_state = {
    # Product state
    "product_name": str,                    # Current product being analyzed
    "product_candidates": List[AppCandidate],  # Search results for disambiguation
    "selected_apps": Dict[str, str],        # {source: app_id} selected by user
    
    # Pipeline state
    "pipeline_status": str,                 # "idle" | "scraping" | "processing" | "ready"
    "pipeline_warnings": List[str],         # Warnings from scrapers
    "pipeline_progress": float,             # 0.0 to 1.0
    
    # Data state
    "raw_reviews": List[RawReview],
    "processed_insights": ProcessedInsights,
    
    # Chat state
    "messages": List[dict],                 # [{"role": "user|assistant", "content": str}]
    "qa_engine_ready": bool,                # Whether embeddings are indexed
}
```
