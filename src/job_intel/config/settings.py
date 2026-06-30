from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="JOB_INTEL_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: str = "local"
    data_dir: Path = Path("data")
    database_url: str = "sqlite:///./data/job_intel.db"
    secrets_dir: Path | None = None
    llm_model: str | None = None
    openai_api_key: str | None = Field(default=None, alias="OPENAI_API_KEY")
    openai_base_url: str | None = Field(default=None, alias="OPENAI_BASE_URL")
    github_token: str | None = None
    cnblogs_token: str | None = None


def get_settings() -> Settings:
    return Settings()
