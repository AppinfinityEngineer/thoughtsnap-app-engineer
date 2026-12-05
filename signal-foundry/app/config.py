from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    app_env: str = "development"
    database_url: str = "sqlite:///./signal_foundry.db"
    secret_key: str = ""
    admin_username: str = "admin"
    admin_password: str = ""
    public_base_url: str = "http://127.0.0.1:8000"
    admin_notification_email: str = ""
    companies_house_api_key: str = ""
    email_provider: Literal["console", "smtp", "graph"] = "console"
    send_enabled: bool = False
    customer_digest_send_enabled: bool = False
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = ""
    smtp_from_name: str = "Thought Snap Labs | TenderSignal"
    smtp_security: Literal["starttls", "ssl"] = "starttls"
    graph_tenant_id: str = ""
    graph_client_id: str = ""
    graph_client_secret: str = ""
    outreach_test_email: str = ""
    outreach_max_per_run: int = Field(20, ge=1, le=20)
    min_outreach_days_to_deadline: int = Field(7, ge=1)
    company_verification_cache_hours: int = Field(24, ge=1, le=168)
    outreach_delay_seconds: float = Field(15, ge=0)
    match_threshold: int = Field(75, ge=0, le=100)
    fts_lookback_days: int = Field(3, ge=1)
    cf_lookback_days: int = Field(3, ge=1)
    procurement_max_pages: int = Field(100, ge=1)
    request_timeout: float = 45
    digest_timezone: str = "Europe/London"
    digest_max_items: int = Field(10, ge=1, le=50)
    minimum_deadline_hours: int = Field(24, ge=0)
    future_max_days: int = Field(90, ge=1)
    corporate_types: list[str] = ["ltd", "plc", "llp", "private-limited-guarant-nsc"]
    generic_prefixes: list[str] = [
        "info",
        "sales",
        "hello",
        "enquiries",
        "office",
        "contact",
        "admin",
        "business",
        "tenders",
        "procurement",
    ]
    personal_email_domains: list[str] = [
        "gmail.com",
        "yahoo.com",
        "hotmail.com",
        "outlook.com",
        "icloud.com",
        "yahoo.co.uk",
        "hotmail.co.uk",
        "outlook.co.uk",
        "live.com",
        "live.co.uk",
        "msn.com",
        "aol.com",
        "proton.me",
        "protonmail.com",
        "gmx.com",
        "mail.com",
    ]
    score_weights: dict[str, int] = {
        "cpv": 75,
        "title": 25,
        "description": 15,
        "geography": 10,
        "geography_miss": -25,
        "sme": 10,
        "value": 5,
        "excluded": -40,
        "deadline": -30,
        "evidence_cap": 75,
    }
    score_bands: dict[str, int] = {"EXCELLENT MATCH": 90, "STRONG MATCH": 75, "POSSIBLE MATCH": 60}

    @model_validator(mode="after")
    def production_safety(self) -> "Settings":
        if self.app_env != "development":
            if len(self.secret_key) < 32 or len(self.admin_password) < 16:
                raise ValueError(
                    "Production requires SECRET_KEY (32+ chars) and ADMIN_PASSWORD (16+ chars)"
                )
            if not self.public_base_url.startswith("https://"):
                raise ValueError("Production requires HTTPS PUBLIC_BASE_URL")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
