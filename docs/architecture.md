# AgentTree architecture

## Runtime shape

AgentTree is a FastAPI control plane that coordinates a small agent hierarchy and enforces transactional tool policy before business state is mutated.

```
CLI / dashboard / demo scripts
            |
            v
FastAPI routes (backend/app/main.py)
            |
            +--> HierarchyService  (run/agent lifecycle metadata)
            +--> SupervisorService (managed worker processes)
            +--> GatewayService    (credentials + authorization + audit decisions)
            +--> StagingService    (transaction journal + commit/abort semantics)
            +--> BedrockService    (optional model delegation/conversation)
            +--> AWSObservabilityService (redacted event export)
            |
            v
SQLite (backend/agenttree.db)
```

## Transaction flow

1. `POST /runs` creates a run and seeds deterministic demo fixtures.
2. `POST /runs/{run_id}/agents` registers parent/child workers with branch-scoped policies.
3. `POST /runs/{run_id}/supervise` launches managed worker processes.
4. Workers call `gateway/execute` with server-issued credentials.
5. Writes are staged in `journal` (never directly committed).
6. Supervisor/operator marks a branch ready, then commits or aborts it.

If policy is violated, the branch is contained: credentials are revoked, staged effects are aborted, and only the violating branch is stopped.

## Core persistence tables

- `runs`: run metadata and top-level status.
- `agents`: hierarchy, process metadata, runtime status.
- `branches`: branch transaction state machine.
- `agent_sessions`: hashed capability tokens bound to one agent/branch.
- `journal`: staged tool effects with idempotency keys and versions.
- `business_orders` / `business_accounts`: committed business state.
- `audit_events`: append-only operational trail.

## Configuration model

Runtime config is centralized in `backend/app/config.py` (`AppConfig.from_env`):

- CORS and base URL (`AGENTTREE_CORS_ORIGINS`, `AGENTTREE_BASE_URL`)
- worker launch/readiness/request limits
- Bedrock region/model selection
- live-demo fallback policy (`AGENTTREE_LIVE_DEMO_FALLBACK_ENABLED`)

This keeps orchestration behavior deterministic across local runs and CI.

## Reliability controls

- Worker startup handshake with timeout (`WORKER_READY` contract).
- Scoped branch containment on disallowed tool calls.
- Idempotency enforcement for staged writes.
- Version checks before commit; conflicts convert to `COMMIT_REJECTED`.
- Commit failure rollback with explicit terminal state (`COMMIT_FAILED`).
- Event export redacts credential/token/secret-like fields.
