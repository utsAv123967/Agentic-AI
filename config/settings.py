import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    """Centralized configuration loaded from environment variables."""

    # --- LLM (Ollama Local) ---
    OLLAMA_MODEL: str = os.getenv("OLLAMA_MODEL", "llama3.2")
    OLLAMA_BASE_URL: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    LLM_TEMPERATURE: float = float(os.getenv("LLM_TEMPERATURE", "0"))

    # --- LLM (Gemini Cloud) — uncomment to switch back ---
    # GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    # LLM_MODEL: str = os.getenv("LLM_MODEL", "gemini-2.5-flash")

    # --- SAP ---
    SAP_BASE_URL: str = os.getenv("SAP_BASE_URL", "")
    SAP_API_KEY: str = os.getenv("SAP_API_KEY", "")

    # --- Flask ---
    FLASK_DEBUG: bool = os.getenv("FLASK_DEBUG", "true").lower() == "true"
    FLASK_HOST: str = os.getenv("FLASK_HOST", "0.0.0.0")
    FLASK_PORT: int = int(os.getenv("FLASK_PORT", "5000"))

    # --- Memory ---
    SESSION_TTL_MINUTES: int = int(os.getenv("SESSION_TTL_MINUTES", "30"))

    # --- Summarization ---
    DEFAULT_VERBOSITY: str = os.getenv("DEFAULT_VERBOSITY", "concise")

    # --- Logging ---
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
    LOG_DIR: str = os.getenv("LOG_DIR", "logs")


settings = Settings()
