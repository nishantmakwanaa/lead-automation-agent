"""Application configuration loaded from environment variables."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROVIDER_BASE_URLS: dict[str, str] = {
    "openai": "https://api.openai.com/v1",
    "groq": "https://api.groq.com/openai/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "openrouter": "https://openrouter.ai/api/v1",
}


class Settings(BaseSettings):
    """Runtime settings for Lead Automation Agent."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = Field(default="development")
    app_name: str = Field(default="lead-automation-agent")
    log_level: str = Field(default="INFO")
    database_url: str = Field(default="sqlite:///./lead_automation.db")
    cors_allow_origins: str = Field(default="*")

    llm_provider: str = Field(default="mock")
    llm_api_key: str = Field(default="")
    llm_model: str = Field(default="gpt-4o-mini")
    llm_base_url: str = Field(default="")
    llm_timeout_seconds: float = Field(default=20.0, gt=0)
    llm_max_retries: int = Field(default=1, ge=0, le=3)

    supabase_url: str = Field(default="")
    supabase_anon_key: str = Field(default="")
    supabase_service_role_key: str = Field(default="")

    outbound_enabled: bool = Field(default=False)
    outbound_provider: str = Field(default="mock")
    outbound_api_key: str = Field(default="")
    outbound_rate_limit_per_minute: int = Field(default=10, ge=1)
    ingress_rate_limit_per_minute: int = Field(default=60, ge=1)

    prompt_variant: str = Field(default="qualification-v1")
    rubric_version: str = Field(default="v1")

    langfuse_public_key: str = Field(default="")
    langfuse_secret_key: str = Field(default="")
    langfuse_host: str = Field(default="")

    @property
    def effective_llm_provider(self) -> str:
        """Return 'mock' when provider is unset or API key is missing for remote providers."""
        provider = (self.llm_provider or "mock").strip().lower()
        if provider in ("", "mock"):
            return "mock"
        if provider in PROVIDER_BASE_URLS and not self.llm_api_key.strip():
            return "mock"
        return provider

    @property
    def effective_llm_base_url(self) -> str:
        """Resolve base URL from explicit LLM_BASE_URL or provider default."""
        if self.llm_base_url.strip():
            return self.llm_base_url.strip().rstrip("/")
        return PROVIDER_BASE_URLS.get(self.effective_llm_provider, "https://api.openai.com/v1")


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
