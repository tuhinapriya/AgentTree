from __future__ import annotations

import os
from dataclasses import dataclass


DEFAULT_CORS_ORIGINS = (
    "http://localhost:5173",
    "http://localhost:5174",
    "http://127.0.0.1:5173",
    "http://127.0.0.1:5174",
    "http://0.0.0.0:5173",
    "http://0.0.0.0:5174",
)


def _read_positive_int(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None:
        return default
    try:
        parsed = int(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc
    if parsed <= 0:
        raise ValueError(f"{name} must be greater than zero")
    return parsed


def _read_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"{name} must be a boolean")


def _read_list(name: str, default: tuple[str, ...]) -> tuple[str, ...]:
    value = os.getenv(name)
    if value is None:
        return default
    items = tuple(item.strip() for item in value.split(",") if item.strip())
    return items or default


@dataclass(frozen=True)
class AppConfig:
    cors_origins: tuple[str, ...]
    cors_origin_regex: str
    agenttree_base_url: str
    worker_ready_timeout_seconds: int
    worker_request_timeout_seconds: int
    worker_model_timeout_seconds: int
    worker_max_turns: int
    live_demo_fallback_enabled: bool
    aws_region: str
    aws_bedrock_model_id: str

    @property
    def aws_credentials_present(self) -> bool:
        return bool(os.getenv("AWS_ACCESS_KEY_ID") and os.getenv("AWS_SECRET_ACCESS_KEY"))

    @classmethod
    def from_env(cls) -> "AppConfig":
        return cls(
            cors_origins=_read_list("AGENTTREE_CORS_ORIGINS", DEFAULT_CORS_ORIGINS),
            cors_origin_regex=os.getenv("AGENTTREE_CORS_ORIGIN_REGEX", r"https?://(localhost|127\.0\.0\.1):517[3-9]"),
            agenttree_base_url=os.getenv("AGENTTREE_BASE_URL", "http://127.0.0.1:8000").rstrip("/"),
            worker_ready_timeout_seconds=_read_positive_int("AGENTTREE_WORKER_READY_TIMEOUT_SECONDS", 10),
            worker_request_timeout_seconds=_read_positive_int("AGENTTREE_WORKER_REQUEST_TIMEOUT_SECONDS", 10),
            worker_model_timeout_seconds=_read_positive_int("AGENTTREE_WORKER_MODEL_TIMEOUT_SECONDS", 60),
            worker_max_turns=_read_positive_int("AGENTTREE_WORKER_MAX_TURNS", 6),
            live_demo_fallback_enabled=_read_bool("AGENTTREE_LIVE_DEMO_FALLBACK_ENABLED", True),
            aws_region=os.getenv("AWS_REGION", "us-east-1"),
            aws_bedrock_model_id=os.getenv("AWS_BEDROCK_MODEL_ID", "amazon.nova-micro-v1:0"),
        )
