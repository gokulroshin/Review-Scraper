# 🔍 AI-Powered Product Review Intelligence Tool

An end-to-end AI application built in Python and Streamlit designed for Product Managers, UX Researchers, and Growth Analysts to automate secondary user research for product management case studies.

The system scrapes customer reviews concurrently across **Google Play Store**, **Apple App Store**, and **Reddit**, cleans noise/URLs, scores per-review sentiment, extracts **Top 10 Pain Points** and **Top 10 Pros** using **Groq LLM (Llama 3.3 70B Versatile)** Map-Reduce, and provides a grounded **Vector RAG Q&A interface (ChromaDB + SentenceTransformers)**.

---

## 🌟 Key Features

1. **Multi-Source Parallel Scraping**:
   - **Google Play Store**: App candidate resolution & paginated review extraction via `google-play-scraper`.
   - **Apple App Store**: Candidate resolution via iTunes API & review scraping via `app-store-scraper`.
   - **Reddit Community Discussions**: Posts & comments extraction via PRAW with upvote and length relevance filtering.
2. **Robust Storage & Caching Layer**:
   - SQLite (`./data/reviews.db`) configured with WAL mode (`PRAGMA journal_mode=WAL;`), busy timeout (`30000ms`), Foreign Keys, and primary key deduplication.
   - Configurable 24-hour cache TTL to avoid redundant API scraping.
3. **6-Step Cleaning & Sentiment Pipeline**:
   - HTML stripping, URL removal, NFC unicode normalization, whitespace collapsing, English language detection (`langdetect`), and short noise filtering.
   - Per-review sentiment polarity scoring via `TextBlob` (-1.0 to +1.0).
4. **Map-Reduce LLM Insight Summarization**:
   - **MAP Phase**: Batch review analysis (~50 reviews/batch) via Groq LLM.
   - **REDUCE Phase**: Deduplication, frequency summation, severity scoring (1-5), and representative verbatim quote selection.
5. **Grounded Vector RAG Q&A Engine**:
   - Persistent ChromaDB vector store (`./data/chroma`) with cosine distance indexing using `sentence-transformers/all-MiniLM-L6-v2` (384d).
   - Similarity threshold rejection (min 0.3 similarity) for off-topic query protection.
   - Grounded LLM responses featuring expandable **View Cited Review Sources** cards with star ratings and similarity confidence scores.
6. **Interactive Dashboard & Plotly Visualizations**:
   - Rating distribution bar chart, monthly volume trend line chart, source share donut chart, and sentiment breakdown by platform.
7. **Comprehensive Export Subsystem**:
   - Download Executive PDF Reports (`fpdf2`), Executive Markdown Case Studies (`.md`), Insights CSV, and Raw Reviews CSV.

---

## 🛠️ Architecture Overview

```mermaid
graph TD
    User([User / Product Manager]) -->|Search Query| Streamlit[Streamlit UI app.py]
    Streamlit -->|Orchestrate| Scraper[Multi-Source Scraper Orchestrator]
    
    subgraph Multi-Source Scrapers
        Scraper --> PlayStore[Google Play Store]
        Scraper --> AppStore[Apple App Store]
        Scraper --> Reddit[Reddit API PRAW]
    end
    
    Scraper -->|Save Raw Reviews| SQLite[(SQLite DB ./data/reviews.db)]
    Scraper --> Pipeline[Cleaning & Sentiment Pipeline]
    
    Pipeline -->|Text Cleaning & Sentiment| GroqMapReduce[Groq LLM Map-Reduce Engine]
    GroqMapReduce -->|Extract Top 10 Pain Points & Pros| ProcessedInsights[Processed Insights]
    ProcessedInsights -->|Cache Insights| SQLite
    
    Pipeline -->|Vector Embeddings| VectorStore[(ChromaDB Vector Store ./data/chroma)]
    
    Streamlit -->|Render Visualizations| DashUI[Plotly Charts & Ranked Theme Cards]
    Streamlit -->|Download Reports| Exporter[Export Subsystem PDF / Markdown / CSV]
    
    User -->|Natural Language Q&A| RAG[Vector RAG QA Engine]
    RAG -->|Similarity Search| VectorStore
    VectorStore -->|Context Snippets| RAG
    RAG -->|Grounded Answer + Citations| Streamlit
```

---

## 🚀 Quick Start Guide

### Prerequisites
- Python 3.10+
- Groq API Key (Free at [console.groq.com](https://console.groq.com/))
- Reddit API Credentials (*Optional*, for Reddit discussions)

### 1. Clone & Setup Virtual Environment
```bash
# Clone the repository
git clone https://github.com/your-username/review-scraper.git
cd review-scraper

# Create virtual environment
python -m venv venv

# Activate virtual environment
# Windows (PowerShell):
.\venv\Scripts\Activate.ps1
# Linux/macOS:
source venv/bin/activate
```

### 2. Install Dependencies
```bash
# Install app-store-scraper without strict metadata conflicts
pip install app-store-scraper==0.3.5 --no-deps

# Install remaining requirements
pip install -r requirements.txt
```

### 3. Configure API Credentials
Copy `.env.example` to `.env` and insert your credentials:
```bash
cp .env.example .env
```
Edit `.env`:
```ini
GROQ_API_KEY=gsk_your_groq_api_key_here
REDDIT_CLIENT_ID=your_reddit_client_id_here
REDDIT_CLIENT_SECRET=your_reddit_client_secret_here
REDDIT_USER_AGENT=review-scraper/1.0
```

### 4. Run the Streamlit Application
```bash
streamlit run app.py
```
Open your browser at `http://localhost:8501`.

---

## 🧪 Running Automated Unit Tests

Run all 34 unit tests covering storage, scrapers, text cleaner, sentiment scoring, Map-Reduce insights, vector RAG, Plotly charts, and export reports:
```bash
python -m unittest discover tests
```

---

## 🐳 Docker Deployment

Build and run using Docker:
```bash
# Build Docker image
docker build -t review-scraper:latest .

# Run Docker container
docker run -d -p 8501:8501 --env-file .env --name review-scraper-app review-scraper:latest
```
Access the application at `http://localhost:8501`.

---

## ☁️ Deploying to Streamlit Community Cloud

1. Push your repository to GitHub.
2. Log into [Streamlit Community Cloud](https://streamlit.io/cloud) and create a **New App**.
3. Select your repository, branch (`main`), and main file path (`app.py`).
4. Under **Advanced Settings → Secrets**, paste the contents of `.streamlit/secrets.toml.example` filled with your actual API keys.
5. Click **Deploy!**

---

## 📄 License
MIT License. Free for academic, personal, and commercial product research case studies.
