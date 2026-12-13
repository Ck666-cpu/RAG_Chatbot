from pydantic import BaseModel
import os
from dotenv import load_dotenv

# load .env from the backend directory (where this app runs from)
load_dotenv()


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


_DEFAULT_CORS = "http://localhost,http://localhost:80,http://localhost:8501,http://127.0.0.1,http://127.0.0.1:8501"


class Settings(BaseModel):
    # runtime
    APP_ENV: str = os.getenv("APP_ENV", "development").lower()
    DEBUG: bool = _env_bool("DEBUG", False)

    database_path: str = os.getenv("SQLITE_PATH", "app.db")
    token_ttl_minutes: int = _env_int("TOKEN_TTL_MINUTES", 720)
    cors_allow_origins: list[str] = [
        o.strip() for o in os.getenv("CORS_ALLOW_ORIGINS", _DEFAULT_CORS).split(",") if o.strip()
    ]

    # login brute-force protection
    LOGIN_MAX_ATTEMPTS: int = _env_int("LOGIN_MAX_ATTEMPTS", 5)
    LOGIN_WINDOW_SECONDS: int = _env_int("LOGIN_WINDOW_SECONDS", 300)
    LOGIN_LOCKOUT_SECONDS: int = _env_int("LOGIN_LOCKOUT_SECONDS", 900)

    # ai configuration
    OLLAMA_BASE_URL: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
    LLM_MODEL: str = os.getenv("LLM_MODEL", "phi3:3.8b-instruct")
    LLM_NUM_CTX: int = _env_int("LLM_NUM_CTX", 4096)
    EMBEDDING_MODEL: str = os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
    RERANKER_MODEL: str = os.getenv("RERANKER_MODEL", "BAAI/bge-reranker-base")

    # retrieval tuning (previously hard-coded in crag_service)
    RETRIEVAL_TOP_K: int = _env_int("RETRIEVAL_TOP_K", 30)
    RERANK_TOP_N: int = _env_int("RERANK_TOP_N", 5)
    HYBRID_SEARCH: bool = _env_bool("HYBRID_SEARCH", True)
    HYBRID_RRF_K: int = _env_int("HYBRID_RRF_K", 60)
    MIN_RETRIEVAL_SCORE: float = _env_float("MIN_RETRIEVAL_SCORE", 0.42)
    LOW_CONFIDENCE_SCORE: float = _env_float("LOW_CONFIDENCE_SCORE", 0.5)
    SCOPED_SEMANTIC_SUPPORT: float = _env_float("SCOPED_SEMANTIC_SUPPORT", 0.46)
    CORRECTIVE_RETRY: bool = _env_bool("CORRECTIVE_RETRY", True)
    MAX_HISTORY_TURNS: int = _env_int("MAX_HISTORY_TURNS", 10)
    SUGGEST_FOLLOWUPS: bool = _env_bool("SUGGEST_FOLLOWUPS", True)
    CHUNK_SIZE: int = _env_int("CHUNK_SIZE", 512)
    CHUNK_OVERLAP: int = _env_int("CHUNK_OVERLAP", 50)

    # database
    QDRANT_URL: str = os.getenv("QDRANT_URL", "http://localhost:6333")
    # when set, Qdrant runs embedded in the backend process and stores data at this
    # path (no separate Qdrant server). Used by the single-container showcase.
    QDRANT_PATH: str = os.getenv("QDRANT_PATH", "")
    COLLECTION_NAME: str = os.getenv("COLLECTION_NAME", "crag_llamaindex")

    # showcase / demo mode: on start, ingest the sample documents from DEMO_DATA_DIR
    # when the collection is empty, and create a staff account that can read them.
    DEMO_MODE: bool = _env_bool("DEMO_MODE", False)
    DEMO_DATA_DIR: str = os.getenv(
        "DEMO_DATA_DIR", os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "demo_data")
    )
    DEMO_USERNAME: str = os.getenv("DEMO_USERNAME", "demo")
    DEMO_PASSWORD: str = os.getenv("DEMO_PASSWORD", "")
    # show the demo staff login on the login page (handy for interviewers)
    DEMO_SHOW_CREDENTIALS: bool = _env_bool("DEMO_SHOW_CREDENTIALS", True)

    # serve the built Angular app from this directory (single-container deployment)
    STATIC_DIR: str = os.getenv("STATIC_DIR", "")

    # external chart extraction (OpenAI). Off unless explicitly enabled, because it
    # sends answer text to a third-party API.
    ENABLE_EXTERNAL_CHARTS: bool = _env_bool("ENABLE_EXTERNAL_CHARTS", False)
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    OPENAI_MODEL: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

    @property
    def is_production(self) -> bool:
        return self.APP_ENV in {"prod", "production"}


settings = Settings()
