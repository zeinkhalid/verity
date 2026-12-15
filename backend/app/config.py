"""Application configuration for VERITY."""

from pathlib import Path
from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

# Load .env from repo root (verity/.env) and backend/.env into os.environ
# so both VERITY_* settings and provider keys (GEMINI_API_KEY, OPENAI_API_KEY) work everywhere.
_REPO_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(_REPO_ROOT / ".env", override=False)
load_dotenv(Path(".env"), override=False)


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_prefix="VERITY_",
        env_file=(_REPO_ROOT / ".env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # LLM defaults (Gemini Interactions API primary + OpenAI/Ollama optional fallback)
    llm_provider: str = "gemini"
    llm_model: str = "gemini/gemini-4-hydrogen"
    escalation_model: str = "gemini/gemini-3.5-flash-lite"

    # Local ML models (run locally at $0 API cost)
    embedding_backend: str = "auto"  # "fastembed" | "hash" | "auto"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    nli_backend: str = "auto"  # "onnx" | "transformers" | "heuristic" | "auto"
    nli_model: str = "Xenova/nli-deberta-v3-small"

    # Storage: embedded SQLite by default, or persistent PostgreSQL (Neon/Render/Supabase)
    # when VERITY_DATABASE_URL or DATABASE_URL is set to a postgres:// / postgresql:// URI.
    data_dir: Path = Path("./data")
    db_path: Path = Path("./data/verity.db")
    database_url: str = ""

    # Optional Google Sign-In OAuth Client ID (free via Google Cloud Console)
    google_client_id: str = ""

    # Optional Sign-In Email Notifications (Brevo HTTP API, Resend HTTP API, or Gmail SMTP)
    app_url: str = "https://verity-alpha-wheat.vercel.app"
    email_from: str = ""
    email_from_name: str = "verity by Zein Khalid"
    email_reply_to: str = ""
    brevo_api_key: str = ""
    resend_api_key: str = ""
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 465
    smtp_user: str = ""
    smtp_app_password: str = ""

    # Production CORS (comma-separated explicit origins + optional regex for Vercel previews)
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    cors_origin_regex: str = r"https://.*\.vercel\.app"

    # Deterministic chunking & hybrid retrieval defaults
    chunk_target_chars: int = 700
    chunk_max_chars: int = 1200
    chunk_overlap_sentences: int = 1
    top_k_per_channel: int = 8
    max_spans_per_doc: int = 2
    rrf_k: int = 60


settings = Settings()
