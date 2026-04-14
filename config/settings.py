"""
config/settings.py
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
    ollama_model: str = "phi3:mini"
    ollama_timeout: int = 180        # was missing → AttributeError at startup
    ollama_max_tokens: int = 80     # was missing + reduced: 512→120→80 for speed
    ollama_num_ctx: int = 512        # NEW: context window. default 2048 → 4× too slow on CPU

    # ── Optional Integrations ─────────────────────────
    n8n_basic_auth_active: bool = False
    n8n_basic_auth_user: str = ""
    n8n_basic_auth_password: str = ""

    gmail_credentials_path: str = ""
    gmail_token_path: str = ""
    gmail_sender_address: str = ""

    sheets_spreadsheet_id: str = ""
    slack_webhook_url: str = ""

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()