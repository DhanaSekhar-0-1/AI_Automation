"""
config/settings.py
Central configuration loaded from .env via pydantic-settings.
All modules import from here — never read os.environ directly.

CONFIRMED STILL MISSING in the uploaded version:
  - ollama_timeout    → .env has OLLAMA_TIMEOUT=180 but settings drops it
                        → ollama_client reads settings.ollama_timeout → AttributeError
  - ollama_max_tokens → .env has OLLAMA_MAX_TOKENS=512 but settings drops it
                        → ollama_client reads settings.ollama_max_tokens → AttributeError
  Both are silently dropped by extra="ignore" — no crash warning, just wrong behavior.
"""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # ── Core ─────────────────────────────
    app_env: str = "development"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    log_level: str = "INFO"
    webhook_secret: str = ""

    # ── Airtable ─────────────────────────
    airtable_api_key: str
    airtable_base_id: str
    airtable_leads_table: str = "Leads"
    airtable_conversations_table: str = "Conversations"
    airtable_tasks_table: str = "Tasks"

    # ── Ollama ───────────────────────────
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "mistral:latest"
    ollama_timeout: int = 180        # was missing → AttributeError in OllamaClient
    ollama_max_tokens: int = 256     # was missing → AttributeError in OllamaClient
                                     # 256 tokens: faster generation, enough for all responses

    # ── Optional Integrations ─────────────────────────
    n8n_basic_auth_active: bool = False
    n8n_basic_auth_user: str = ""
    n8n_basic_auth_password: str = ""

    gmail_credentials_path: str = ""
    gmail_token_path: str = ""
    gmail_sender_address: str = ""

    sheets_spreadsheet_id: str = ""
    slack_webhook_url: str = ""

    # ── Config ───────────────────────────
    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()