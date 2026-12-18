"""Minimal identity-aware worker runtime managed by AgentTree's supervisor."""

from __future__ import annotations

import argparse
import json
import os
import signal
import sys
import threading
import time
from datetime import datetime, timezone

import requests


def main() -> int:
    parser = argparse.ArgumentParser(description="AgentTree managed worker")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--agent-id", required=True)
    parser.add_argument("--role", choices=("parent", "order", "account"), required=True)
    args = parser.parse_args()

    stopping = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stopping.set())
    signal.signal(signal.SIGINT, lambda *_: stopping.set())
    print(json.dumps({
        "type": "WORKER_READY",
        "run_id": args.run_id,
        "agent_id": args.agent_id,
        "role": args.role,
        "pid": os.getpid(),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }), flush=True)
    if os.getenv("AGENTTREE_WORKER_EMIT_STDERR_AFTER_READY"):
        print("worker-ready-stderr", file=sys.stderr, flush=True)

    task = os.getenv("AGENTTREE_TASK")
    credential = os.getenv("AGENTTREE_CREDENTIAL")
    base_url = os.getenv("AGENTTREE_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
    if task and credential:
        _run_agent_task(base_url, args.run_id, args.agent_id, args.role, task, credential)

    while not stopping.wait(1):
        pass
    return 0


def _run_agent_task(base_url, run_id, agent_id, role, task, credential):
    max_turns = _read_positive_int("AGENTTREE_WORKER_MAX_TURNS", 6)
    request_timeout = _read_positive_int("AGENTTREE_WORKER_REQUEST_TIMEOUT_SECONDS", 10)
    model_timeout = _read_positive_int("AGENTTREE_WORKER_MODEL_TIMEOUT_SECONDS", 60)
    retries = _read_non_negative_int("AGENTTREE_WORKER_REQUEST_RETRIES", 1)
    messages = [{"role": "user", "content": [{"text": task}]}]
    headers = {"Authorization": f"Bearer {credential}"}

    for _ in range(max_turns):
        model_response = _request_with_retry(
            "POST",
            f"{base_url}/runs/{run_id}/agents/{agent_id}/model/converse",
            timeout=model_timeout,
            retries=retries,
            headers=headers,
            payload={"messages": messages},
        )
        model_response.raise_for_status()
        result = model_response.json()
        message = result["message"]
        messages.append(message)
        tool_uses = [block["toolUse"] for block in message.get("content", []) if "toolUse" in block]
        if not tool_uses:
            if result.get("stop_reason") != "end_turn":
                raise RuntimeError(f"Model ended unexpectedly: {result.get('stop_reason')}")
            completed = _request_with_retry(
                "POST",
                f"{base_url}/runs/{run_id}/agents/{agent_id}/complete",
                timeout=request_timeout,
                retries=retries,
                headers=headers,
            )
            completed.raise_for_status()
            return

        tool_results = []
        for tool_use in tool_uses:
            response = _request_with_retry(
                "POST",
                f"{base_url}/runs/{run_id}/gateway/execute",
                timeout=request_timeout,
                retries=retries,
                payload={
                    "agent_id": agent_id,
                    "credential": credential,
                    "tool": tool_use["name"],
                    "arguments": tool_use.get("input", {}),
                    "origin": "MODEL",
                    "idempotency_key": tool_use.get("toolUseId"),
                },
            )
            if response.status_code == 403:
                agent_state = _request_with_retry(
                    "GET",
                    f"{base_url}/runs/{run_id}/agents/{agent_id}",
                    timeout=request_timeout,
                    retries=retries,
                )
                if agent_state.ok and agent_state.json().get("status") in {"STOPPING", "STOPPED", "FAILED"}:
                    return
            if response.ok:
                content = [{"json": response.json()}]
                status = "success"
            else:
                content = [{"text": response.text[:1000]}]
                status = "error"
            tool_results.append({
                "toolResult": {
                    "toolUseId": tool_use["toolUseId"],
                    "content": content,
                    "status": status,
                }
            })
        messages.append({"role": "user", "content": tool_results})

    raise RuntimeError("Agent reached the model-turn limit without completing the task")


def _request_with_retry(method, url, timeout, retries, headers=None, payload=None):
    last_error = None
    for attempt in range(retries + 1):
        try:
            return requests.request(
                method=method,
                url=url,
                json=payload,
                headers=headers,
                timeout=timeout,
            )
        except requests.RequestException as exc:
            last_error = exc
            if attempt >= retries:
                break
            time.sleep(0.25 * (attempt + 1))
    raise RuntimeError(f"Worker request failed for {method} {url}: {last_error}") from last_error


def _read_positive_int(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None:
        return default
    parsed = int(value)
    if parsed <= 0:
        raise ValueError(f"{name} must be greater than zero")
    return parsed


def _read_non_negative_int(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None:
        return default
    parsed = int(value)
    if parsed < 0:
        raise ValueError(f"{name} must be non-negative")
    return parsed


if __name__ == "__main__":
    raise SystemExit(main())
