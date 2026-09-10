from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse


def _bool_env(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"{name} must be a boolean")


def _int_env(name: str, default: int, minimum: int, maximum: int) -> int:
    value = int(os.getenv(name, str(default)))
    if not minimum <= value <= maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum}")
    return value


@dataclass(frozen=True)
class Settings:
    username: str
    password: str
    alternate_passwords: tuple[str, ...]
    database_path: Path
    market_data_path: Path
    log_level: str
    max_upload_bytes: int
    azure_openai_endpoint: str | None
    azure_openai_deployment: str
    azure_openai_api_version: str
    azure_openai_api_key: str | None
    azure_openai_use_managed_identity: bool
    idealista_list_url: str = "https://www.idealista.com/"

    @classmethod
    def from_env(cls) -> Settings:
        username = os.getenv("APP_USERNAME", "").strip()
        password = os.getenv("APP_PASSWORD", "")
        if not username:
            raise ValueError("APP_USERNAME is required")
        if len(password) < 12:
            raise ValueError("APP_PASSWORD must contain at least 12 characters")
        alternates = tuple(
            value
            for value in (
                candidate.strip()
                for candidate in os.getenv("APP_PASSWORD_ALTERNATES", "").split(",")
            )
            if value
        )
        if any(len(value) < 12 for value in alternates):
            raise ValueError(
                "each APP_PASSWORD_ALTERNATES entry must contain at least 12 characters"
            )
        endpoint = os.getenv("AZURE_OPENAI_ENDPOINT", "").strip() or None
        api_key = os.getenv("AZURE_OPENAI_API_KEY", "").strip() or None
        use_identity = _bool_env("AZURE_OPENAI_USE_MANAGED_IDENTITY", False)
        if use_identity and not endpoint:
            raise ValueError(
                "AZURE_OPENAI_ENDPOINT is required when managed identity is enabled"
            )
        idealista_url = os.getenv("IDEALISTA_LIST_URL", "").strip() or "https://www.idealista.com/"
        parsed_url = urlparse(idealista_url)
        hostname = (parsed_url.hostname or "").lower()
        if parsed_url.scheme != "https" or not (
            hostname == "idealista.com" or hostname.endswith(".idealista.com")
        ):
            raise ValueError("IDEALISTA_LIST_URL must be an idealista.com HTTPS URL")
        return cls(
            username=username,
            password=password,
            alternate_passwords=alternates,
            database_path=Path(os.getenv("APP_DATABASE_PATH", "data/housing.db")),
            market_data_path=Path(os.getenv("MARKET_DATA_PATH", "datasets.json")),
            log_level=os.getenv("APP_LOG_LEVEL", "INFO").upper(),
            max_upload_bytes=_int_env("MAX_UPLOAD_MB", 12, 1, 30) * 1024 * 1024,
            azure_openai_endpoint=endpoint,
            azure_openai_deployment=os.getenv(
                "AZURE_OPENAI_DEPLOYMENT", "gpt-4-1-mini"
            ).strip(),
            azure_openai_api_version=os.getenv(
                "AZURE_OPENAI_API_VERSION", "2024-10-21"
            ).strip(),
            azure_openai_api_key=api_key,
            azure_openai_use_managed_identity=use_identity,
            idealista_list_url=idealista_url,
        )

    @property
    def ai_configured(self) -> bool:
        return bool(
            self.azure_openai_endpoint
            and (self.azure_openai_api_key or self.azure_openai_use_managed_identity)
        )
