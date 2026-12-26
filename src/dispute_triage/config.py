from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # The provider's own key (DEEPSEEK_API_KEY and so on) also sits in .env, so ignore extras.
    model_config = SettingsConfigDict(env_file=".env", env_prefix="TRIAGE_", extra="ignore")

    model: str = "deepseek:deepseek-flash"
    database_url: str = "sqlite+aiosqlite:///./triage.db"
