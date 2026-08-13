import os
import logging
from dataclasses import dataclass, field
from typing import List, Optional
from dotenv import load_dotenv

# Load .env files if available
load_dotenv()
if os.path.exists(".env copy.example"):
    load_dotenv(".env copy.example")
if os.path.exists(".env.local"):
    load_dotenv(".env.local")

@dataclass
class AppConfig:
    """Application Configuration Dataclass containing all system tunables."""
    groq_api_key: str = ""
    reddit_client_id: str = ""
    reddit_client_secret: str = ""
    reddit_user_agent: str = "review-scraper/1.0"
    
    # Scraping limits & caching
    max_reviews_per_source: int = 500
    scrape_cache_ttl_hours: int = 24
    request_delay_seconds: float = 1.0
    max_retries: int = 3
    
    # LLM Settings
    groq_model: str = "llama-3.3-70b-versatile"
    llm_temperature: float = 0.3
    llm_max_tokens: int = 4096
    batch_size_for_map: int = 50
    
    # RAG Settings
    embedding_model: str = "all-MiniLM-L6-v2"
    embedding_batch_size: int = 64
    rag_top_k: int = 10
    rag_min_similarity: float = 0.3
    
    # Storage Paths
    data_dir: str = "./data"
    sqlite_db_name: str = "reviews.db"
    chroma_dir: str = "./data/chroma"
    
    # Logging
    log_level: str = "INFO"
    
    # Validation state
    missing_required_keys: List[str] = field(default_factory=list)


def _get_config_val(key: str, default: str = "") -> str:
    """Read configuration value with hierarchy: os.getenv -> st.secrets -> default."""
    val = os.getenv(key)
    if val:
        return val
    try:
        import streamlit as st
        if hasattr(st, "secrets") and key in st.secrets:
            return str(st.secrets[key])
    except Exception:
        pass
    return default


def setup_logging(log_level: str = "INFO") -> None:
    """Configure Python logging module with appropriate level and formatting."""
    numeric_level = getattr(logging, log_level.upper(), logging.INFO)
    logging.basicConfig(
        level=numeric_level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        force=True
    )


def load_config() -> AppConfig:
    """
    Load application configuration from environment / secrets.
    Validates required keys and sets up data directories.
    """
    log_level = _get_config_val("LOG_LEVEL", "INFO")
    setup_logging(log_level)
    logger = logging.getLogger("config")
    
    groq_api_key = _get_config_val("GROQ_API_KEY", "")
    reddit_client_id = _get_config_val("REDDIT_CLIENT_ID", "")
    reddit_client_secret = _get_config_val("REDDIT_CLIENT_SECRET", "")
    
    missing_keys = []
    if not groq_api_key:
        missing_keys.append("GROQ_API_KEY")
    if not reddit_client_id or not reddit_client_secret:
        missing_keys.append("REDDIT_CLIENT_ID / REDDIT_CLIENT_SECRET")

    data_dir = _get_config_val("DATA_DIR", "./data")
    chroma_dir = _get_config_val("CHROMA_DIR", "./data/chroma")

    config = AppConfig(
        groq_api_key=groq_api_key,
        reddit_client_id=reddit_client_id,
        reddit_client_secret=reddit_client_secret,
        reddit_user_agent=_get_config_val("REDDIT_USER_AGENT", "review-scraper/1.0"),
        max_reviews_per_source=int(_get_config_val("MAX_REVIEWS_PER_SOURCE", "500")),
        scrape_cache_ttl_hours=int(_get_config_val("SCRAPE_CACHE_TTL_HOURS", "24")),
        request_delay_seconds=float(_get_config_val("REQUEST_DELAY_SECONDS", "1.0")),
        max_retries=int(_get_config_val("MAX_RETRIES", "3")),
        groq_model=_get_config_val("GROQ_MODEL", "llama-3.3-70b-versatile"),
        llm_temperature=float(_get_config_val("LLM_TEMPERATURE", "0.3")),
        llm_max_tokens=int(_get_config_val("LLM_MAX_TOKENS", "4096")),
        batch_size_for_map=int(_get_config_val("BATCH_SIZE_FOR_MAP", "50")),
        embedding_model=_get_config_val("EMBEDDING_MODEL", "all-MiniLM-L6-v2"),
        embedding_batch_size=int(_get_config_val("EMBEDDING_BATCH_SIZE", "64")),
        rag_top_k=int(_get_config_val("RAG_TOP_K", "10")),
        rag_min_similarity=float(_get_config_val("RAG_MIN_SIMILARITY", "0.3")),
        data_dir=data_dir,
        sqlite_db_name=_get_config_val("SQLITE_DB_NAME", "reviews.db"),
        chroma_dir=chroma_dir,
        log_level=log_level,
        missing_required_keys=missing_keys
    )
    
    # Ensure local data directories exist
    os.makedirs(config.data_dir, exist_ok=True)
    os.makedirs(config.chroma_dir, exist_ok=True)
    
    logger.info("Application configuration loaded.")
    if missing_keys:
        logger.warning("Missing optional/required configuration keys: %s", ", ".join(missing_keys))
        
    return config
