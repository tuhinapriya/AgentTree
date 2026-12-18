from __future__ import annotations

import time
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
import requests

from agents.worker import _request_with_retry
from backend.app.config import AppConfig
from backend.app.services.supervisor import SupervisorService


def test_app_config_reads_runtime_overrides(monkeypatch):
    monkeypatch.setenv("AGENTTREE_BASE_URL", "http://localhost:9000/")
    monkeypatch.setenv("AGENTTREE_CORS_ORIGINS", "http://localhost:3000, https://example.com")
    monkeypatch.setenv("AGENTTREE_WORKER_MAX_TURNS", "9")
    monkeypatch.setenv("AGENTTREE_LIVE_DEMO_FALLBACK_ENABLED", "false")

    config = AppConfig.from_env()

    assert config.agenttree_base_url == "http://localhost:9000"
    assert config.cors_origins == ("http://localhost:3000", "https://example.com")
    assert config.worker_max_turns == 9
    assert config.live_demo_fallback_enabled is False


def test_app_config_rejects_invalid_positive_integer(monkeypatch):
    monkeypatch.setenv("AGENTTREE_WORKER_REQUEST_TIMEOUT_SECONDS", "0")
    with pytest.raises(ValueError, match="greater than zero"):
        AppConfig.from_env()


def test_supervisor_ready_reader_times_out_for_unresponsive_worker():
    class SlowStdout:
        def readline(self):
            time.sleep(0.2)
            return ""

    process = SimpleNamespace(stdout=SlowStdout())
    with pytest.raises(RuntimeError, match="within"):
        SupervisorService._read_worker_ready_line(process, 0.01)


def test_worker_request_retry_recovers_from_transient_error():
    response = Mock(status_code=200)
    with patch(
        "agents.worker.requests.request",
        side_effect=[requests.RequestException("temporary"), response],
    ) as request:
        actual = _request_with_retry("GET", "http://localhost:8000/health", timeout=1, retries=1)

    assert actual is response
    assert request.call_count == 2
