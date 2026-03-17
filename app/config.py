from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql://legal_user:legal_pass@localhost:5432/legal_docs"
    app_env: str = "development"
    notification_email_enabled: bool = False
    # Fraction of lines that must differ to trigger a notification (0.0–1.0)
    # 0.05 means at least 5% of lines must change
    significant_change_threshold: float = 0.05


settings = Settings()
