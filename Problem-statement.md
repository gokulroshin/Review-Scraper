# Problem Statement: AI-Powered Product Review Intelligence Tool

## Context
I am building a tool to automate secondary user research for product management case studies. The tool should scrape and analyze product reviews from multiple platforms, extract structured insights, and allow conversational querying of the review data.

## Objective
Build a web application that, given the name of any product, automatically collects reviews from Google Play Store, Apple App Store, and Reddit, then generates:
1. Rating statistics and visualizations
2. Top 10 Pain Points (ranked by frequency/severity)
3. Top 10 Pros (ranked by frequency/positive sentiment)
4. An interactive Q&A interface where the user can ask natural-language questions about the review data and get answers grounded in the actual scraped reviews

---

## Functional Requirements

### 1. Input
- A single search field where the user enters a product name (e.g., "Zomato", "ChatGPT", "Notion").
- Optional: allow the user to disambiguate if multiple matching apps/subreddits are found (show a short list with icons/descriptions to select from).
- Optional: allow the user to specify a date range for reviews (e.g., last 6 months, last 1 year, all time).

### 2. Data Collection
Scrape/collect reviews from three sources:

**a. Google Play Store**
- Fetch reviews using an unofficial Play Store scraping approach (e.g., `google-play-scraper` npm/python package) — no official public API exists for review data.
- Capture: review text, star rating, date, username (optional), app version, thumbs-up count.

**b. Apple App Store**
- Fetch reviews using the App Store RSS review feed or a library like `app-store-scraper`.
- Capture: review text, star rating, date, username (optional), app version.

**c. Reddit**
- Use the official Reddit API (via PRAW or Reddit's OAuth API) to search for posts and comments mentioning the product name across relevant subreddits.
- Capture: post/comment text, upvotes, subreddit, date, permalink.
- Apply basic relevance filtering (keyword match + minimum upvote/comment length threshold) to avoid noise.

**d. Rate limits & compliance**
- Respect each platform's rate limits and terms of service.
- Add retry/backoff logic for failed requests.
- Cache raw scraped data locally (e.g., SQLite or JSON files) to avoid re-scraping on every query.

### 3. Data Processing & Insight Generation
- Clean and normalize review text (remove emojis/noise if needed, but preserve sentiment-bearing content).
- Compute rating statistics:
  - Average rating (overall, and per source)
  - Rating distribution (1-5 stars, histogram)
  - Review volume over time (trend line)
  - Source-wise comparison (Play Store vs App Store vs Reddit sentiment)
- Use an LLM (Groq API — e.g., Llama 3.3 70B or a similar fast Groq-hosted model) to:
  - Cluster reviews into themes
  - Extract and rank the **Top 10 Pain Points** with a representative quote/example and approximate frequency for each
  - Extract and rank the **Top 10 Pros** with a representative quote/example and approximate frequency for each
  - Assign a sentiment score to each review/comment (positive/neutral/negative)
- Store processed insights in a structured format (JSON) that can be reused for the Q&A feature without reprocessing.

### 4. Interactive Query Interface
- Provide a chat-style input box below the insights dashboard.
- The user can ask free-form questions about the reviews, e.g.:
  - "What do users say about the pricing?"
  - "Are there complaints about customer support?"
  - "How has sentiment changed over the last 3 months?"
- Implement this using a Retrieval-Augmented Generation (RAG) approach:
  - Embed all collected reviews using a lightweight sentence embedding model (e.g., `sentence-transformers/all-MiniLM-L6-v2`) with a vector store like Chroma/FAISS
  - On each user query, retrieve the most relevant reviews and pass them as context to a Groq-hosted LLM to generate a grounded, cited answer
  - Where possible, show 1-2 example review snippets that support the answer

### 5. Output / Dashboard
- A clean single-page dashboard showing:
  - Product name/icon and overall average rating (large, prominent)
  - Rating distribution chart
  - Review volume trend chart
  - Two side-by-side ranked lists: Top 10 Pain Points and Top 10 Pros (each with an example quote and source tag)
  - Source breakdown (number of reviews pulled from each platform)
  - Chat/query box at the bottom
- Allow exporting the insights (pros/cons list + stats) as a PDF or CSV for use in case study slides.

---

## Non-Functional Requirements
- **Tech stack:** Streamlit (Python) for the full app — single codebase covering the scraping pipeline, insight generation, dashboard UI, and chat interface. Streamlit is preferred over a Vercel + Railway split-stack setup here because:
  - The app is primarily data/LLM-pipeline driven (scraping → processing → chat), not a UI-heavy product, so a separate React frontend adds complexity without real benefit.
  - Streamlit lets one Python codebase handle scraping, insight generation, charts (via `st.plotly_chart`/`st.bar_chart`), and the chat interface (`st.chat_input`/`st.chat_message`) without managing a separate frontend/backend deployment and API layer.
  - Faster to build and iterate on for a case-study tool with a single active user, and free/simple to deploy via Streamlit Community Cloud.
  - If the tool later needs to scale to multiple concurrent users, background job queues, or a more custom UI, migrate to a **Vercel (Next.js frontend) + Railway (FastAPI backend)** split — Antigravity should structure the code (clear separation of scraper/processing/insight modules from the UI layer) so this migration is straightforward later.
  - Use SQLite for local caching/storage of scraped reviews and generated insights.
- **LLM:** Use the Groq API (e.g., Llama 3.3 70B or an equivalent fast Groq-hosted model) for summarization, theme extraction, and the Q&A/RAG layer. Groq is chosen for its low-latency inference, which keeps the insight-generation and chat response times fast.
- **Performance:** Full pipeline (scrape → process → generate insights) for one product should complete within 2-5 minutes for ~500-1000 reviews combined across sources.
- **Error handling:** Gracefully handle products with very few or no reviews on a given platform (skip that source, show a note in the UI).
- **Extensibility:** Code should be modular so additional sources (e.g., Twitter/X, G2, Trustpilot) can be added later with minimal changes.
- **Config:** API keys (Reddit, Groq) should be loaded from environment variables / a `.env` / `secrets.toml` file, not hardcoded.

---

## Deliverables
1. A working Streamlit application runnable locally with `streamlit run app.py`.
2. Modular scraper modules for Play Store, App Store, and Reddit (kept separate from the UI code so they can be reused if the app is later migrated to a Vercel + Railway split-stack architecture).
3. An insight-generation pipeline using the Groq API for theme/pros/cons extraction.
4. A RAG-based Q&A module (embeddings + vector store) wired into Streamlit's chat components (`st.chat_input`/`st.chat_message`).
5. A dashboard UI (within the same Streamlit app) showing stats, pros/cons, and the chat interface.
6. A README explaining setup, required API keys (Reddit, Groq), and how to run the app locally and deploy it on Streamlit Community Cloud.

---

## Success Criteria
- Given any well-known product name, the app returns a populated dashboard within a few minutes.
- The Top 10 Pain Points and Top 10 Pros are specific and non-generic (not just "app is good"/"app is bad" but concrete themes like "frequent crashes on Android 14" or "excellent customer support response time").
- The chat interface answers questions using actual review content, not generic LLM knowledge, and cites example snippets.
- The tool can be reused across different products without code changes — only the product name input changes.
