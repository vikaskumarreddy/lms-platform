from functools import lru_cache
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_ENV: str = "development"
    APP_NAME: str = "Axisora Forge Media Engine"
    APP_DOMAIN: str = "studio.axisoraforge.in"
    API_PUBLIC_URL: str = "https://studio.axisoraforge.in"
    FRONTEND_PUBLIC_URL: str = "https://studio.axisoraforge.in"
    CORS_ORIGINS: str = "https://studio.axisoraforge.in,http://localhost:4200"

    # Security
    JWT_SECRET_KEY: str = "dev-only-jwt-secret-change-in-production-64-chars-minimum-ok"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    TOKEN_ENCRYPTION_KEY: str = ""
    N8N_WEBHOOK_SECRET: str = "dev-only-n8n-webhook-secret-change-in-production"

    # Seed Admin
    SEED_ADMIN_EMAIL: str = "admin@axisoraforge.in"
    SEED_ADMIN_PASSWORD: str = "Axisora@2026!"
    SEED_ADMIN_NAME: str = "Axisora Forge Admin"

    # Database & Redis
    DATABASE_URL: str = "postgresql+psycopg://axisora:axisora_dev_pass@postgres:5432/axisora_media"
    REDIS_URL: str = "redis://redis:6379/0"
    WORKER_CONCURRENCY: int = 2
    RENDER_WORKER_CONCURRENCY: int = 1
    SCHEDULER_ENABLED: bool = True
    SCHEDULER_INTERVAL_SEC: int = 30

    # Storage
    STORAGE_BACKEND: str = "local"
    LOCAL_STORAGE_PATH: str = "/data/media"
    TEMP_STORAGE_PATH: str = "/data/tmp"
    MEDIA_RETENTION_DAYS_TEMP: int = 3
    S3_ENDPOINT_URL: str = ""
    S3_BUCKET: str = ""
    S3_REGION: str = "ap-south-1"
    S3_ACCESS_KEY_ID: str = ""
    S3_SECRET_ACCESS_KEY: str = ""

    # Budget (INR)
    MONTHLY_BUDGET_INR: float = 1000.0
    DAILY_BUDGET_INR: float = 50.0
    BUDGET_ALERT_THRESHOLD_PERCENT: float = 80.0
    USD_TO_INR_RATE: float = 85.0

    # AI Providers
    DEFAULT_AI_PROVIDER: str = "auto"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash"
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "llama-3.3-70b-versatile"
    OPENAI_API_KEY: str = ""
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    OPENAI_MODEL: str = "gpt-4o-mini"
    OLLAMA_BASE_URL: str = ""
    OLLAMA_MODEL: str = "llama3.2"

    # TTS
    DEFAULT_TTS_PROVIDER: str = "edge_tts"
    AZURE_SPEECH_KEY: str = ""
    AZURE_SPEECH_REGION: str = "centralindia"
    ELEVENLABS_API_KEY: str = ""

    # Optional Search
    BRAVE_SEARCH_API_KEY: str = ""
    SERPER_API_KEY: str = ""
    TAVILY_API_KEY: str = ""

    # Free Licensed Stock Footage & Optional Paid AI Video Adapters
    PEXELS_API_KEY: str = ""
    PIXABAY_API_KEY: str = ""
    FAL_API_KEY: str = ""

    # YouTube OAuth
    YOUTUBE_CLIENT_ID: str = ""
    YOUTUBE_CLIENT_SECRET: str = ""
    YOUTUBE_REDIRECT_URI: str = "https://studio.axisoraforge.in/api/publishing/oauth/youtube/callback"

    # Instagram OAuth / Unified Login / Direct System User Token
    INSTAGRAM_APP_ID: str = ""
    INSTAGRAM_APP_SECRET: str = ""
    INSTAGRAM_CONFIG_ID: str = ""
    INSTAGRAM_ACCESS_TOKEN: str = ""
    INSTAGRAM_BUSINESS_ACCOUNT_ID: str = ""
    INSTAGRAM_REDIRECT_URI: str = "https://studio.axisoraforge.in/api/publishing/oauth/instagram/callback"
    INSTAGRAM_GRAPH_VERSION: str = "v21.0"

    # Notifications
    NOTIFICATION_WEBHOOK_URL: str = ""
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = ""
    ADMIN_NOTIFICATION_EMAIL: str = ""

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
