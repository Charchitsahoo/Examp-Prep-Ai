import re
from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from .analysis.stats import Weights

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    database_url: str = f"sqlite:///{(BACKEND_DIR / 'data' / 'examprep.db').as_posix()}"
    storage_dir: Path = BACKEND_DIR / "data" / "uploads"
    # No default: the app must not start with a guessable signing key.
    secret_key: str
    token_ttl_minutes: int = 60 * 24
    cookie_secure: bool = False
    max_upload_mb: int = 25
    max_pdf_pages: int = 500
    max_ocr_pages: int = 100
    worker_enabled: bool = True
    # The worker is woken when work is queued; this is only a fallback check. It is long
    # so that a serverless database such as Neon can sleep.
    worker_idle_seconds: float = 900
    registration_open: bool = True
    # Comma-separated sites allowed to change data, e.g. https://my-app.vercel.app
    allowed_origins: str = ""
    docs_enabled: bool = True
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_fallback_model: str = "gemini-3.6-flash"
    # Vector search. Without QDRANT_URL an embedded on-disk store is used.
    qdrant_url: str | None = None
    qdrant_api_key: SecretStr | None = None
    qdrant_path: str = str(BACKEND_DIR / "data" / "qdrant")
    model_cache_dir: Path = BACKEND_DIR / "data" / "models"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    reranker_model: str = "Xenova/ms-marco-MiniLM-L-6-v2"
    # A passage is kept if the reranker score OR the embedding similarity is high enough.
    min_rerank_score: float = -9.0
    min_similarity: float = 0.66
    similar_question_threshold: float = 0.82
    # Used to match questions to topics only when no language model is available.
    min_topic_similarity: float = 0.62
    # Priority score weights, e.g. PRIORITY_WEIGHTS='{"frequency":0.5,"marks":0.5}'
    priority_weights: Weights = Weights()

    @field_validator("database_url")
    @classmethod
    def _use_installed_driver(cls, url: str) -> str:
        # Neon and others give postgresql://, which would need a different driver.
        return re.sub(r"^postgres(ql)?://", "postgresql+psycopg://", url)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if len(settings.secret_key) < 32:
        raise RuntimeError("SECRET_KEY must be at least 32 characters")
    return settings
