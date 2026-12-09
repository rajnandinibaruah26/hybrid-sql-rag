from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    admin_db_url: str = "postgresql://postgres:admin_pass@localhost:5432/expense_auditor"
    readonly_db_url: str = "postgresql://readonly_ai:readonly_pass@localhost:5432/expense_auditor"
    openai_api_key: str
    openai_base_url: str = "https://api.openai.com/v1"
    chat_model: str = "gpt-4o-mini"
    embedding_model: str = "text-embedding-3-small"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()