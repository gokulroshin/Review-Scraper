import streamlit as st

from config import load_config
from storage.db import DatabaseManager, slugify_product_name
from scrapers.orchestrator import scrape_all, search_candidates_all
from scrapers import default_registry
from processing.cleaner import clean_reviews
from processing.sentiment import enrich_reviews_with_sentiment
from processing.insights import InsightGenerator
from rag.qa import QAEngine
from ui.dashboard import (
    render_product_header,
    render_metrics_row,
    render_charts_section,
    render_insights_section,
    render_top_past_year_reviews_section,
    render_export_section
)
from ui.chat import render_chat_interface

# Streamlit Page Setup
st.set_page_config(
    page_title="AI Product Review Intelligence",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom UI Styling
st.markdown("""
<style>
    .main .block-container { padding-top: 2rem; padding-bottom: 3rem; }
    .stMetric { background-color: rgba(255, 255, 255, 0.05); padding: 12px; border-radius: 8px; border: 1px solid rgba(255,255,255,0.1); }
    div[data-testid="stExpander"] { background-color: rgba(255, 255, 255, 0.02); border-radius: 8px; border: 1px solid rgba(255, 255, 255, 0.08); }
</style>
""", unsafe_allow_html=True)

# Load configuration and system engines at startup
config = load_config()
db = DatabaseManager(db_path=f"{config.data_dir}/{config.sqlite_db_name}")
insight_gen = InsightGenerator(config=config)
qa_engine = QAEngine(config=config)

# Initialize Session State Variables
if "messages" not in st.session_state:
    st.session_state.messages = []
if "pipeline_status" not in st.session_state:
    st.session_state.pipeline_status = "idle"  # idle | processing | ready | error
if "product_name" not in st.session_state:
    st.session_state.product_name = ""
if "raw_reviews" not in st.session_state:
    st.session_state.raw_reviews = []
if "cleaned_reviews" not in st.session_state:
    st.session_state.cleaned_reviews = []
if "processed_insights" not in st.session_state:
    st.session_state.processed_insights = None
if "pipeline_warnings" not in st.session_state:
    st.session_state.pipeline_warnings = []
if "rag_indexed" not in st.session_state:
    st.session_state.rag_indexed = False

# Sidebar System Status & Cached Product Tracking
with st.sidebar:
    st.title("⚙️ System Status")
    
    if config.missing_required_keys:
        st.warning("⚠️ **Missing Credentials**")
        for key in config.missing_required_keys:
            st.write(f"- `{key}`")
        st.caption("Add missing keys in `.env` to enable full Reddit scraping and Groq AI features.")
    else:
        st.success("✅ System Fully Configured")
        
    st.divider()
    st.markdown("### Active Configuration")
    st.info(
        f"**LLM Model:** `{config.groq_model}`\n\n"
        f"**Embedding Model:** `{config.embedding_model}`\n\n"
        f"**Cache TTL:** `{config.scrape_cache_ttl_hours}h`"
    )

    st.divider()
    st.markdown("### 📚 Cached Products")
    cached_products = db.list_products()
    if cached_products:
        for p in cached_products[:6]:
            count = db.get_review_count(p['product_id'])
            st.write(f"- **{p['product_name']}** ({count} reviews)")
    else:
        st.caption("No cached products stored.")

# Header
st.title("🔍 Product Review Intelligence Tool")
st.caption("Automated secondary user research and insights dashboard for product management case studies")

st.divider()

# Search Input Form
with st.form("search_form"):
    col1, col2 = st.columns([4, 1])
    with col1:
        search_input = st.text_input(
            "Enter Product Name",
            value=st.session_state.product_name,
            placeholder="e.g., Zomato, WhatsApp, Notion, ChatGPT"
        )
    with col2:
        st.write("") # Alignment spacing
        st.write("") 
        search_submit = st.form_submit_button("🔍 Analyze Product", use_container_width=True)

# Pipeline Execution Handler with Top-Level Error Boundary
try:
    if search_submit and search_input.strip():
        product_name = search_input.strip()
        product_slug = slugify_product_name(product_name)
        st.session_state.product_name = product_name
        st.session_state.messages = [] # Reset chat history for new product query
        st.session_state.rag_indexed = False

        # Check if fresh cached insights & reviews exist in SQLite DB (ensuring valid non-empty themes)
        cached_insights = db.get_insights(product_slug)
        has_themes = cached_insights and (len(cached_insights.pain_points) > 0 or len(cached_insights.pros) > 0)
        if cached_insights and has_themes and db.is_cache_fresh(product_slug, ttl_hours=config.scrape_cache_ttl_hours):
            st.info(f"⚡ Loaded fresh cached review insights for **{product_name}** from SQLite database.")
            st.session_state.processed_insights = cached_insights
            raw_reviews = db.get_reviews(product_slug)
            st.session_state.raw_reviews = raw_reviews
            st.session_state.cleaned_reviews = clean_reviews(raw_reviews)
            st.session_state.pipeline_warnings = []
            st.session_state.pipeline_status = "ready"
        else:
            st.session_state.pipeline_status = "processing"
            
            with st.status(f"Executing Intelligence Pipeline for '{product_name}'...", expanded=True) as status_box:
                # 1. Scraping
                st.write("📥 1/3 Scraping reviews concurrently from Google Play, App Store, and Reddit...")
                reviews, warnings = scrape_all(
                    product_name=product_name,
                    config=config,
                    registry=default_registry,
                    db_manager=db
                )
                st.session_state.raw_reviews = reviews
                st.session_state.pipeline_warnings = warnings

                if not reviews:
                    status_box.update(label="❌ No reviews found for this product query.", state="error", expanded=False)
                    st.session_state.pipeline_status = "ready"
                    st.session_state.processed_insights = None
                else:
                    # 2. Cleaning & Sentiment Scoring
                    st.write("🧹 2/3 Cleaning text, normalizing unicode, and scoring per-review sentiment...")
                    cleaned = clean_reviews(reviews)
                    enriched = enrich_reviews_with_sentiment(cleaned)
                    st.session_state.cleaned_reviews = enriched

                    # 3. LLM Map-Reduce Insights
                    st.write("🤖 3/3 Generating Top 10 Pain Points & Pros via Groq LLM Map-Reduce...")
                    insights = insight_gen.generate(product_name, enriched)
                    
                    # Persist to SQLite
                    db.save_insights(product_slug, insights)
                    st.session_state.processed_insights = insights
                    st.session_state.pipeline_status = "ready"
                    
                    status_box.update(
                        label=f"✅ Intelligence pipeline complete! Analyzed {insights.total_reviews} reviews.",
                        state="complete",
                        expanded=False
                    )

    # Render Full Dashboard, Downloads, & Chat UI if Ready
    if st.session_state.pipeline_status == "ready" and st.session_state.product_name:
        insights = st.session_state.processed_insights
        warnings = st.session_state.pipeline_warnings
        cleaned_reviews = st.session_state.cleaned_reviews

        if warnings:
            for w in warnings:
                if "⚠️" in w or "failed" in w:
                    st.warning(w)
                else:
                    st.info(w)

        if not insights:
            st.error("No reviews or insights could be generated for this product. Please check the spelling or try another product.")
        else:
            # Dashboard Header & Summary Metrics
            render_product_header(st.session_state.product_name, insights)
            st.write("")
            render_metrics_row(insights)
            st.divider()

            # Plotly Interactive Visualizations Grid
            render_charts_section(insights, cleaned_reviews)

            # Ranked Pain Points & Pros Cards
            render_insights_section(insights)

            # Top 10 Past Year Reviews (Ranked by Keywords & Themes)
            render_top_past_year_reviews_section(insights)

            # Report & Dataset Downloads
            render_export_section(insights, cleaned_reviews)

            # Grounded RAG Chat Interface
            render_chat_interface(st.session_state.product_name, cleaned_reviews, qa_engine)


    elif st.session_state.pipeline_status == "idle":
        # Landing View
        col1, col2 = st.columns([2, 1])

        with col1:
            st.subheader("Welcome to AI Product Review Intelligence")
            st.write(
                "Enter any product name above (e.g. *Zomato*, *Notion*, *ChatGPT*) to automatically scrape customer reviews "
                "from **Google Play Store**, **Apple App Store**, and **Reddit**, compute sentiment trends, extract Top 10 Pain Points & Pros, "
                "and converse with review data using RAG Q&A."
            )

        with col2:
            st.subheader("Pipeline Milestones")
            st.markdown("""
            - [x] **Phase 1:** Project Scaffolding & Config
            - [x] **Phase 2:** Storage Layer & Data Models
            - [x] **Phase 3:** Multi-Source Scraper Subsystem
            - [x] **Phase 4:** Sentiment & LLM Insight Pipeline
            - [x] **Phase 5:** Vector RAG Engine & Q&A
            - [x] **Phase 6:** Dashboard UI & Plotly Charts
            - [x] **Phase 7:** Export & Cloud Deployment
            """)

except Exception as ex:
    st.error(f"❌ An unexpected error occurred during execution: `{str(ex)}`")
    st.caption("Please verify network connectivity, API credentials in `.env`, or try searching another product.")
    if st.button("🔄 Retry Pipeline"):
        st.session_state.pipeline_status = "idle"
        st.rerun()
