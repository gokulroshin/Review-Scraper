# Project Context: AI-Powered Product Review Intelligence Tool

## 1. What This Project Is

A **Streamlit-based web application** that automates secondary user research for product management case studies. Given any product name, it scrapes reviews from multiple platforms, generates structured insights (pain points, pros, sentiment), and provides a conversational Q&A interface grounded in real review data.

**Primary user:** A product manager preparing case studies who needs quick, data-backed insights from real user reviews without manually reading hundreds of them.

---

## 2. Core Capabilities

| Capability | Description |
|---|---|
| **Multi-source scraping** | Collect reviews from Google Play Store, Apple App Store, and Reddit |
| **Rating analytics** | Average ratings, distribution histograms, volume trends, source-wise comparison |
| **LLM-powered insights** | Top 10 Pain Points and Top 10 Pros, ranked by frequency/severity, with representative quotes |
| **Sentiment analysis** | Per-review sentiment scoring (positive / neutral / negative) and theme clustering |
| **RAG-based Q&A** | Chat interface where users ask natural-language questions answered using actual review content |
| **Export** | PDF / CSV export of insights for use in case study slides |

---

## 3. Architecture Overview

```
┌─────────────────────────────────────────────────────────┐
│                   Streamlit App (app.py)                 │
│  ┌───────────┐  ┌──────────────┐  ┌──────────────────┐  │
│  │ Dashboard  │  │ Insights     │  │ Chat / Q&A       │  │
│  │ UI Layer   │  │ Display      │  │ Interface        │  │
│  └─────┬─────┘  └──────┬───────┘  └────────┬─────────┘  │
│        │               │                    │            │
│  ┌─────▼───────────────▼────────────────────▼─────────┐  │
│  │              Processing Pipeline                    │  │
│  │  ┌──────────┐  ┌──────────────┐  ┌──────────────┐  │  │
│  │  │ Scrapers │  │ Insight Gen  │  │ RAG Engine   │  │  │
│  │  │ (modular)│  │ (Groq LLM)  │  │ (Embed+VDB)  │  │  │
│  │  └────┬─────┘  └──────┬───────┘  └──────┬───────┘  │  │
│  │       │               │                  │          │  │
│  │  ┌────▼───────────────▼──────────────────▼───────┐  │  │
│  │  │         SQLite Cache / Vector Store            │  │  │
│  │  └───────────────────────────────────────────────┘  │  │
│  └─────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────┘
```

**Single-codebase rationale:** The app is data/LLM-pipeline driven, not UI-heavy. Streamlit handles scraping, processing, charts (`st.plotly_chart`/`st.bar_chart`), and chat (`st.chat_input`/`st.chat_message`) in one Python codebase without a separate frontend/backend.

---

## 4. Tech Stack

| Layer | Technology | Why |
|---|---|---|
| **Frontend + Backend** | Streamlit (Python) | Single codebase; fast to iterate; built-in chart and chat components |
| **LLM Inference** | Groq API (Llama 3.3 70B or equivalent) | Low-latency inference for summarization, theme extraction, and Q&A |
| **Embeddings** | `sentence-transformers/all-MiniLM-L6-v2` | Lightweight, local sentence embeddings for RAG retrieval |
| **Vector Store** | ChromaDB or FAISS | Store and query review embeddings for the Q&A feature |
| **Local Storage** | SQLite | Cache raw scraped data and processed insights to avoid re-scraping |
| **Play Store Scraping** | `google-play-scraper` (Python) | No official API; community package for review extraction |
| **App Store Scraping** | `app-store-scraper` (Python) | RSS feed / library-based review extraction |
| **Reddit** | PRAW / Reddit OAuth API | Official API for searching posts and comments |
| **Charts** | Plotly (via `st.plotly_chart`) | Interactive, publication-quality visualizations |
| **Config** | `.env` / `secrets.toml` | API keys loaded from environment, never hardcoded |

---

## 5. Module Breakdown

```
review-scraper/
├── app.py                     # Streamlit entry point
├── config.py                  # Environment/secrets loading
├── scrapers/
│   ├── __init__.py
│   ├── base.py                # Abstract base scraper interface
│   ├── playstore.py           # Google Play Store scraper
│   ├── appstore.py            # Apple App Store scraper
│   └── reddit.py              # Reddit scraper (PRAW)
├── processing/
│   ├── __init__.py
│   ├── cleaner.py             # Text normalization and cleaning
│   ├── sentiment.py           # Sentiment scoring
│   └── insights.py            # LLM-powered theme extraction (Groq)
├── rag/
│   ├── __init__.py
│   ├── embedder.py            # Sentence embedding pipeline
│   ├── vectorstore.py         # ChromaDB/FAISS wrapper
│   └── qa.py                  # Query → retrieve → generate answer
├── ui/
│   ├── __init__.py
│   ├── dashboard.py           # Stats, charts, pros/cons display
│   └── chat.py                # Chat interface components
├── storage/
│   ├── __init__.py
│   └── db.py                  # SQLite operations for caching
├── export/
│   ├── __init__.py
│   └── exporter.py            # PDF/CSV export logic
├── requirements.txt
├── .env.example
├── secrets.toml.example
└── README.md
```

> **Extensibility note:** Each scraper is a separate module behind a common interface (`base.py`). Adding a new source (e.g., Twitter/X, G2, Trustpilot) means adding one new file in `scrapers/` — no changes to the pipeline or UI.

---

## 6. Data Flow

```mermaid
flowchart TD
    A["User enters product name"] --> B["Scraper orchestrator"]
    B --> C1["Play Store scraper"]
    B --> C2["App Store scraper"]
    B --> C3["Reddit scraper"]
    C1 --> D["Raw reviews → SQLite cache"]
    C2 --> D
    C3 --> D
    D --> E["Text cleaning & normalization"]
    E --> F["Sentiment scoring"]
    F --> G["LLM insight generation (Groq)"]
    G --> H["Structured insights JSON"]
    H --> I["Dashboard display"]
    E --> J["Embed reviews → Vector store"]
    J --> K["User asks question"]
    K --> L["Retrieve relevant reviews"]
    L --> M["LLM generates grounded answer (Groq)"]
    M --> N["Display answer with cited snippets"]
```

---

## 7. External API Dependencies

| Service | Auth Required | Rate Limits | Notes |
|---|---|---|---|
| **Groq API** | API key | Per-model token/request limits | Used for insight generation and Q&A responses |
| **Reddit API** | OAuth (client ID + secret) | 60 requests/min | Via PRAW; requires registered Reddit app |
| **Google Play Store** | None (unofficial) | Self-imposed throttling | Community scraper; no official API |
| **Apple App Store** | None (RSS/unofficial) | Self-imposed throttling | RSS feed or community scraper |

---

## 8. Data Schema (Per Review)

```json
{
  "id": "unique-review-id",
  "source": "playstore | appstore | reddit",
  "product_name": "Zomato",
  "text": "The delivery tracking is great but...",
  "rating": 4,
  "date": "2026-07-15",
  "username": "user123",
  "app_version": "17.4.2",
  "thumbs_up": 12,
  "subreddit": null,
  "permalink": null,
  "sentiment": "positive",
  "sentiment_score": 0.78
}
```

> Reddit entries use `subreddit` and `permalink` instead of `rating`/`app_version`. The `rating` field is `null` for Reddit reviews.

---

## 9. Key Constraints & Design Decisions

1. **Performance target:** Full pipeline (scrape → process → insights) should complete within **2–5 minutes** for ~500–1000 combined reviews.
2. **Caching is mandatory:** Raw scraped data and generated insights are cached in SQLite to avoid re-scraping on every query.
3. **Graceful degradation:** If a platform returns few/no reviews, skip it and show a note in the UI — don't fail the whole pipeline.
4. **Retry/backoff:** All scrapers must implement retry logic with exponential backoff for transient failures.
5. **Insight quality bar:** Pain points and pros must be specific and concrete (e.g., "frequent crashes on Android 14"), not generic ("app is bad").
6. **Grounded Q&A:** Chat answers must cite actual review snippets, not rely on the LLM's general knowledge.

---

## 10. Future Migration Path

The Streamlit app is the **v1 architecture**. If the tool needs to scale to multiple concurrent users or a richer UI:

| Current (v1) | Future (v2) |
|---|---|
| Streamlit (single process) | **Vercel** (Next.js frontend) + **Railway** (FastAPI backend) |
| Inline scraping | Background job queue (Celery / RQ) |
| SQLite | PostgreSQL |
| Local vector store | Managed vector DB (Pinecone / Weaviate) |

The modular code structure (scrapers, processing, RAG as separate packages) is designed to make this migration straightforward — the UI layer can be swapped without rewriting the pipeline.

---

## 11. Required Environment Variables

```bash
# Groq
GROQ_API_KEY=your-groq-api-key

# Reddit (via PRAW)
REDDIT_CLIENT_ID=your-reddit-client-id
REDDIT_CLIENT_SECRET=your-reddit-client-secret
REDDIT_USER_AGENT=review-scraper/1.0

# Optional
REVIEW_CACHE_DIR=./data        # Where to store SQLite DB
LOG_LEVEL=INFO
```

---

## 12. Success Criteria

- [x] Given any well-known product name → populated dashboard within a few minutes
- [x] Top 10 Pain Points and Pros are **specific and non-generic** with concrete themes and example quotes
- [x] Chat answers use **actual review content** (not generic LLM knowledge) and cite snippets
- [x] Tool is reusable across products — only the product name input changes
- [x] Insights exportable as PDF/CSV for case study preparation
