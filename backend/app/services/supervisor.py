import json
import os
import signal
import subprocess
import sys
import threading
import queue
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import psutil

from backend.app.config import AppConfig
from backend.app.services.demo_policy import EventOrigin


class SupervisorService:
    def __init__(self, database):
        self.database = database
        self.config = AppConfig.from_env()
        self.gateway = None
        self.processes: dict[str, dict[str, Any]] = {}
        self._stderr_drainers: dict[str, dict[str, threading.Thread]] = {}

    def _process_alive(self, pid: int) -> bool:
        try:
            proc = psutil.Process(pid)
            return proc.is_running() and proc.status() != psutil.STATUS_ZOMBIE
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            return False

    def launch(self, run_id: str, agent_ids: list[str], tasks: Optional[dict[str, str]] = None) -> dict[str, Any]:
        if not self.database.run_exists(run_id):
            raise ValueError(f"Run '{run_id}' does not exist")

        started: list[dict[str, Any]] = []
        tasks = tasks or {}
        unknown_task_agents = set(tasks) - set(agent_ids)
        if unknown_task_agents:
            raise ValueError(f"Tasks reference agents that are not being launched: {sorted(unknown_task_agents)}")
        for agent_id in agent_ids:
            agent = self.database.get_agent(run_id, agent_id)
            if agent is None:
                raise ValueError(f"Agent '{agent_id}' does not exist in run '{run_id}'")
            with self.database._connect() as connection:
                branch = connection.execute(
                    "SELECT state FROM branches WHERE run_id = ? AND branch_id = ?",
                    (run_id, agent["branch_id"]),
                ).fetchone()
            if branch is None or branch[0] != "RUNNING":
                raise ValueError(f"Branch '{agent['branch_id']}' is not launchable")

            task = tasks.get(agent_id)
            credential = None
            if task:
                if agent["role"] not in {"order", "account"}:
                    raise ValueError("Only predefined child roles can receive model tasks")
                if self.gateway is None:
                    raise RuntimeError("Gateway is not configured for worker launch")
                credential = self.gateway.issue_credential(
                    run_id, agent_id, origin=EventOrigin.MODEL.value
                )["credential"]
            process, worker_ready = self._spawn_agent_process(run_id, agent, task, credential)
            self.processes.setdefault(run_id, {})[agent_id] = process
            timestamp = datetime.fromtimestamp(
                psutil.Process(process.pid).create_time(), timezone.utc
            ).isoformat()
            self.database.update_agent_state(
                run_id=run_id,
                agent_id=agent_id,
                status="RUNNING",
                task_state="WAITING_FOR_INSTRUCTION",
                pid=process.pid,
                process_create_time=timestamp,
                reset_exit_code=True,
                clear_stopped_at=True,
            )
            started.append({
                "agent_id": agent_id,
                "role": agent["role"],
                "pid": process.pid,
                "status": "RUNNING",
                "process_create_time": timestamp,
                "worker_ready": worker_ready,
            })

        self.database.set_run_status(run_id, "RUNNING")
        return {"run_id": run_id, "started": started}

    def stop_agent(self, run_id: str, agent_id: str) -> dict[str, Any]:
        agent = self.database.get_agent(run_id, agent_id)
        if agent is None:
            raise ValueError(f"Agent '{agent_id}' does not exist in run '{run_id}'")

        pid = agent.get("pid")
        process = self.processes.get(run_id, {}).get(agent_id)

        if pid is not None:
            self.database.update_agent_state(run_id, agent_id, status="STOPPING")

        if process is not None:
            try:
                process.terminate()
                process.wait(timeout=5)
            except Exception:
                pass

        if pid is not None:
            try:
                proc = psutil.Process(pid)
                if self._process_alive(pid):
                    proc.terminate()
                    proc.wait(timeout=5)
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.TimeoutExpired):
                pass

        if pid is not None:
            try:
                proc = psutil.Process(pid)
                if self._process_alive(pid):
                    proc.kill()
                    proc.wait(timeout=5)
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.TimeoutExpired):
                pass

        if pid is not None and self._process_alive(pid):
            self.database.update_agent_state(run_id, agent_id, status="FAILED")
            raise ValueError(f"Unable to terminate agent '{agent_id}'")

        exit_code = process.returncode if process is not None else None
        self._cleanup_agent_stderr_drain(run_id, agent_id, process)

        self.database.update_agent_state(
            run_id=run_id,
            agent_id=agent_id,
            status="STOPPED",
            exit_code=exit_code,
            stopped_at=datetime.now(timezone.utc).isoformat(),
        )
        self.processes.get(run_id, {}).pop(agent_id, None)
        self._sync_run_status(run_id)
        return {"run_id": run_id, "agent_id": agent_id, "status": "STOPPED", "pid": pid}

    def _sync_run_status(self, run_id: str) -> None:
        agents = self.database.get_agents_for_run(run_id)
        statuses = {agent["status"] for agent in agents}
        if statuses.intersection({"RUNNING", "STOPPING"}):
            status = "RUNNING"
        elif statuses and statuses.issubset({"STOPPED", "FAILED"}):
            status = "FAILED" if statuses == {"FAILED"} else "STOPPED"
        else:
            status = "CREATED"
        self.database.set_run_status(run_id, status)

    def request_stop_agent(self, run_id: str, agent_id: str) -> dict[str, Any]:
        """Begin verified stop asynchronously for a worker making its own denied call."""
        agent = self.database.get_agent(run_id, agent_id)
        if agent is None:
            raise ValueError(f"Agent '{agent_id}' does not exist in run '{run_id}'")
        if agent["status"] in {"STOPPED", "FAILED"}:
            return {"run_id": run_id, "agent_id": agent_id, "status": agent["status"]}
        self.database.update_agent_state(run_id, agent_id, status="STOPPING")
        thread = threading.Thread(
            target=self.stop_agent,
            args=(run_id, agent_id),
            name=f"agenttree-stop-{run_id}-{agent_id}",
            daemon=True,
        )
        thread.start()
        return {"run_id": run_id, "agent_id": agent_id, "status": "STOPPING", "pid": agent.get("pid")}

    def verify_worker_completion(self, run_id: str, agent_id: str) -> dict[str, Any]:
        """Accept completion only from an authenticated, live managed worker."""
        agent = self.database.get_agent(run_id, agent_id)
        if agent is None:
            raise ValueError(f"Agent '{agent_id}' does not exist in run '{run_id}'")
        process = self.processes.get(run_id, {}).get(agent_id)
        if process is None or process.poll() is not None or agent["status"] != "RUNNING":
            raise ValueError("Managed worker is not running")
        if agent["role"] not in {"order", "account"}:
            raise ValueError("Only child workers can complete a business task")
        updated = self.database.update_agent_state(
            run_id, agent_id, task_state="COMPLETED"
        )
        if self.gateway is not None:
            self.gateway.record_event(
                run_id, agent_id, "worker.complete", "ALLOW", None, "MODEL"
            )
        return {"run_id": run_id, "agent_id": agent_id, "task_state": updated["task_state"]}

    def monitor_run(self, run_id: str) -> dict[str, Any]:
        if not self.database.run_exists(run_id):
            raise ValueError(f"Run '{run_id}' does not exist")

        updated_agents: list[dict[str, Any]] = []
        for agent in self.database.get_agents_for_run(run_id):
            agent_id = agent["agent_id"]
            status = agent["status"]
            pid = agent.get("pid")

            if status == "STOPPED":
                updated_agents.append(agent)
                continue

            if pid is None:
                status = "FAILED"
            else:
                status = "RUNNING" if self._process_alive(pid) else "FAILED"

            if status != agent["status"]:
                self.database.update_agent_state(
                    run_id=run_id,
                    agent_id=agent_id,
                    status=status,
                    stopped_at=datetime.now(timezone.utc).isoformat() if status == "FAILED" else None,
                    clear_stopped_at=status == "RUNNING",
                )

            updated_agents.append(self.database.get_agent(run_id, agent_id))

        self._sync_run_status(run_id)
        return {"run_id": run_id, "agents": updated_agents}

    def cleanup_run(self, run_id: str) -> dict[str, Any]:
        if not self.database.run_exists(run_id):
            raise ValueError(f"Run '{run_id}' does not exist")

        agents = self.database.get_agents_for_run(run_id)
        for agent in agents:
            if agent["status"] in {"STOPPED", "FAILED"}:
                continue
            try:
                self.stop_agent(run_id, agent["agent_id"])
            except ValueError:
                pass

        self._cleanup_run_stderr_drains(run_id)
        self.processes.pop(run_id, None)
        self._sync_run_status(run_id)
        return {"run_id": run_id, "status": "CLEANED"}

    def _spawn_agent_process(
        self,
        run_id: str,
        agent: dict[str, Any],
        task: str | None = None,
        credential: str | None = None,
    ) -> tuple[subprocess.Popen, dict[str, Any]]:
        worker_path = Path(__file__).resolve().parents[3] / "agents" / "worker.py"
        command = [
            sys.executable,
            str(worker_path),
            "--run-id", run_id,
            "--agent-id", agent["agent_id"],
            "--role", agent["role"],
        ]
        worker_env = {key: value for key, value in os.environ.items() if not key.startswith("AWS_")}
        if task and credential:
            worker_env["AGENTTREE_TASK"] = task
            worker_env["AGENTTREE_CREDENTIAL"] = credential
            worker_env["AGENTTREE_BASE_URL"] = self.config.agenttree_base_url
            worker_env["AGENTTREE_WORKER_MAX_TURNS"] = str(self.config.worker_max_turns)
            worker_env["AGENTTREE_WORKER_REQUEST_TIMEOUT_SECONDS"] = str(self.config.worker_request_timeout_seconds)
            worker_env["AGENTTREE_WORKER_MODEL_TIMEOUT_SECONDS"] = str(self.config.worker_model_timeout_seconds)
        process = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=worker_env,
            start_new_session=True,
        )
        try:
            ready_line = self._read_worker_ready_line(process, self.config.worker_ready_timeout_seconds)
            ready = json.loads(ready_line)
            if (
                ready.get("type") != "WORKER_READY"
                or ready.get("run_id") != run_id
                or ready.get("agent_id") != agent["agent_id"]
                or ready.get("role") != agent["role"]
                or ready.get("pid") != process.pid
            ):
                raise RuntimeError("Worker startup identity did not match the supervisor assignment")
        except Exception as exc:
            process.terminate()
            process.wait(timeout=5)
            stderr = ""
            if process.stderr is not None:
                stderr = process.stderr.read(1000).strip()
            if process.stdout is not None:
                process.stdout.close()
            if process.stderr is not None:
                process.stderr.close()
            detail = f" ({stderr})" if stderr else ""
            raise RuntimeError(f"Worker failed to become ready{detail}") from exc
        if process.stdout is not None:
            process.stdout.close()
        self._start_stderr_drain(run_id, agent["agent_id"], process.stderr)
        return process, ready

    @staticmethod
    def _read_worker_ready_line(process: subprocess.Popen, timeout_seconds: int) -> str:
        if process.stdout is None:
            raise RuntimeError("Worker stdout is unavailable")
        result: queue.Queue[tuple[str, str | Exception]] = queue.Queue(maxsize=1)

        def _reader() -> None:
            try:
                line = process.stdout.readline()
                result.put(("line", line))
            except Exception as exc:
                result.put(("error", exc))

        thread = threading.Thread(target=_reader, daemon=True)
        thread.start()
        try:
            result_type, value = result.get(timeout=timeout_seconds)
        except queue.Empty as exc:
            raise RuntimeError(f"Worker did not emit WORKER_READY within {timeout_seconds}s") from exc
        if result_type == "error":
            raise RuntimeError("Worker startup stream failed") from value  # type: ignore[arg-type]
        if not isinstance(value, str) or not value.strip():
            raise RuntimeError("Worker exited before signaling readiness")
        return value

    def _start_stderr_drain(self, run_id: str, agent_id: str, stream) -> None:
        if stream is None:
            return

        def _drain() -> None:
            try:
                for _ in iter(stream.readline, ""):
                    pass
            except Exception:
                pass

        thread = threading.Thread(
            target=_drain,
            name=f"agenttree-stderr-{run_id}-{agent_id}",
            daemon=True,
        )
        thread.start()
        self._stderr_drainers.setdefault(run_id, {})[agent_id] = thread

    def _cleanup_agent_stderr_drain(
        self,
        run_id: str,
        agent_id: str,
        process: subprocess.Popen | None,
    ) -> None:
        if process is not None and process.stderr is not None:
            try:
                process.stderr.close()
            except Exception:
                pass
        drainer = self._stderr_drainers.get(run_id, {}).pop(agent_id, None)
        if drainer is not None:
            drainer.join(timeout=0.2)
        if not self._stderr_drainers.get(run_id):
            self._stderr_drainers.pop(run_id, None)

    def _cleanup_run_stderr_drains(self, run_id: str) -> None:
        run_drainers = self._stderr_drainers.get(run_id, {})
        if not run_drainers:
            return
        for agent_id in list(run_drainers):
            process = self.processes.get(run_id, {}).get(agent_id)
            self._cleanup_agent_stderr_drain(run_id, agent_id, process)
