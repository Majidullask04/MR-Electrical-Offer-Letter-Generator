from functools import lru_cache
from pathlib import Path

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent

DEFAULT_SECRET_KEY = "dev-only-change-me-please-32-chars-minimum"
DEFAULT_SEED_ADMIN_PASSWORD = "OfferLater!2026"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_env: str = "development"
    app_name: str = "OfferLater"
    api_v1_prefix: str = "/api/v1"
    secret_key: str = "dev-only-change-me-please-32-chars-minimum"
    session_ttl_minutes: int = 480
    frontend_url: str = "http://localhost:3000"
    backend_url: str = "http://localhost:8000"
    cors_origins: str = "http://localhost:3000"

    # Stateless offer verification signing.
    # OFFER_SIGNING_SECRET: 32+ byte secret; REQUIRED and enforced in production.
    # PUBLIC_VERIFY_BASE_URL: public origin used for QR/PDF verification links
    # (e.g. https://www.mrelectricalworks.in). Never embed localhost here.
    offer_signing_secret: str = "dev-only-offer-signing-secret-change-me-32"
    public_verify_base_url: str = "https://www.mrelectricalworks.in"

    database_url: str = (
        "postgresql+psycopg://offerlater:offerlater_dev@localhost:5433/offerlater"
    )

    cookie_secure: bool = False
    cookie_domain: str | None = None

    storage_dir: Path = BASE_DIR / "storage"
    storage_backend: str = "local"
    s3_bucket: str = ""
    s3_endpoint_url: str = ""
    s3_region: str = ""
    s3_access_key: str = ""
    s3_secret_key: str = ""

    email_provider: str = "console"
    email_from: str = "MR. ELECTRICAL WORKS <offers@example.com>"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_use_tls: bool = True
    resend_api_key: str = ""

    rate_limit_enabled: bool = True

    seed_admin_email: str = "admin@mrelectricalworks.in"
    seed_admin_password: str = "OfferLater!2026"
    trusted_proxy_count: int = 1
    frontend_origin: str = "http://localhost:3000"

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        if isinstance(value, str):
            val = value.strip()
            if val.startswith("postgres://"):
                return "postgresql+psycopg://" + val[len("postgres://") :]
            if val.startswith("postgresql://"):
                return "postgresql+psycopg://" + val[len("postgresql://") :]
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() in {"production", "prod"}

    @model_validator(mode="after")
    def production_security_guard(self) -> "Settings":
        if self.is_production:
            if not self.secret_key or len(self.secret_key) < 32 or self.secret_key == DEFAULT_SECRET_KEY:
                raise ValueError(
                    "secret_key must be replaced with a value of at least 32 characters in production."
                )
            if (
                not self.offer_signing_secret
                or len(self.offer_signing_secret) < 32
                or self.offer_signing_secret == "dev-only-offer-signing-secret-change-me-32"
            ):
                raise ValueError(
                    "offer_signing_secret must be set to a value of at least 32 characters in production."
                )
            normalized_verify_url = (self.public_verify_base_url or "").strip().lower()
            if not normalized_verify_url or normalized_verify_url.startswith(
                ("http://localhost", "https://localhost", "http://127.0.0.1", "https://127.0.0.1")
            ):
                raise ValueError(
                    "public_verify_base_url must be a real public origin (not localhost) in production."
                )
            if not self.seed_admin_password or self.seed_admin_password == DEFAULT_SEED_ADMIN_PASSWORD:
                raise ValueError("seed_admin_password must be changed from the default in production.")
            if self.email_provider.strip().lower() == "console":
                raise ValueError("email_provider must not be 'console' in production.")
        return self

    @property
    def session_cookie(self) -> str:
        return "ol_session"

    @property
    def csrf_cookie(self) -> str:
        return "ol_csrf"

    @property
    def storage_path(self) -> Path:
        path = self.storage_dir
        if not path.is_absolute():
            path = BASE_DIR / path
        return path


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
