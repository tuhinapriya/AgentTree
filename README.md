# AgentTree

AgentTree is a transactional governance framework for multi-agent AI systems. It routes protected tool calls through a trusted gateway, stages approved effects, and only commits them after policy and completion checks pass.

The project models a customer-transaction workflow using a coordinator agent and specialized Order and Account worker agents. Each branch records its effects, validates task completion, and aborts unsafe or out-of-scope work while preserving the rest of the workflow. A live dashboard visualizes the runtime hierarchy, tool decisions, staged impacts, and final business state in real time.

The system supports both an Amazon Bedrock-backed live demo path and a deterministic no-AWS fallback for local validation and presentation scenarios. It is built with FastAPI, React + Vite, SQLite-backed state management, and AWS-oriented observability patterns for real-world agent execution tracing.

## Technology stack

- Python + FastAPI for the backend orchestration layer
- React + Vite for the live operational dashboard
- SQLite for run state, agent hierarchy, and transactional records
- Amazon Bedrock for model-backed delegation and runtime reasoning
- AWS credentials, IAM identity, and region configuration for live cloud execution
- AWS observability patterns for event capture, export, and runtime auditing
- Controlled local fallback mode for demos when AWS access is unavailable

## Why this project matters

Modern AI systems require more than prompt execution. They need:

- role-based authorization for protected actions
- execution checkpoints before a change is committed
- isolation of unsafe or out-of-scope tool calls
- observable runtime state across agent branches
- policy enforcement that is independent of the model itself

AgentTree is designed to explore that operational layer directly. It treats agent workflows as transactional systems rather than uncontrolled tool invocations.

## Requirements

- Python 3.11 or newer
- Node.js 20 or newer and npm
- AWS credentials and Bedrock model access for the live model-driven flow
- Optional no-AWS deterministic fallback for local validation and demos

## Install

From the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements-dev.txt
cd frontend
npm ci
cd ..
```

## Run the application

Start the backend in one terminal:

```bash
source .venv/bin/activate
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Start the dashboard in another terminal:

```bash
cd frontend
npm run dev
```

Open the frontend URL in a browser (typically `http://localhost:5173`).

Run the demo from a third terminal:

```bash
source .venv/bin/activate
python cli/agenttree.py demo
```

For the no-AWS deterministic path:

```bash
python cli/agenttree.py demo --controlled
```

## Architecture overview

The system is organized around a few core execution patterns:

- coordinator delegation: a parent agent splits customer work into tasks
- branch execution: worker agents perform scoped actions and record effects
- gateway enforcement: protected tools are authorized through a trusted policy layer
- staged transactions: valid changes are prepared before being committed
- supervisor validation: branch completion is checked before final commit

This yields a clear operational flow: delegate, validate, stage, and commit.

See [docs/architecture.md](docs/architecture.md) for a code-level component and persistence map.

## Model-driven demo configuration

To run the live Bedrock-backed flow, configure AWS credentials in the shell used to start the backend:

```bash
source ./set_aws_creds.sh --session-only
export AWS_REGION=us-east-1
export AWS_BEDROCK_MODEL_ID=amazon.nova-micro-v1:0
```

The selected AWS identity must have permission to call the configured Bedrock model.

Optional runtime configuration:

- `AGENTTREE_BASE_URL` to override worker/CLI backend URL defaults.
- `AGENTTREE_CORS_ORIGINS` (comma-separated) and `AGENTTREE_CORS_ORIGIN_REGEX`.
- `AGENTTREE_WORKER_READY_TIMEOUT_SECONDS`, `AGENTTREE_WORKER_REQUEST_TIMEOUT_SECONDS`,
  `AGENTTREE_WORKER_MODEL_TIMEOUT_SECONDS`, `AGENTTREE_WORKER_MAX_TURNS`.
- `AGENTTREE_LIVE_DEMO_FALLBACK_ENABLED=false` to fail fast instead of automatic controlled fallback.

## Useful commands

```bash
python cli/agenttree.py reset agenttree-live-demo
python cli/agenttree.py status agenttree-live-demo
python cli/agenttree.py events agenttree-live-demo --after-seq 0
python cli/agenttree.py stop agenttree-live-demo --branch order-agent
```

## Validation

From the repository root:

```bash
pytest -q backend/tests
```

From the frontend directory:

```bash
npm test
npm run build
```

The repository includes both a deterministic acceptance flow and a live Bedrock-backed execution path. The no-AWS fallback validates the expected transaction behavior without requiring cloud resources.

GitHub Actions CI now runs the same backend and frontend checks on pull requests and on pushes to `main`.

## Scope and limits

- The commit model applies to the local transactional workflow used by the application.
- AgentTree manages processes it launches and enforces the tool calls that pass through its gateway.
- Permission decisions are controlled by server-side policies, not by the model itself.
- The cloud-backed demo depends on valid AWS credentials, model access, and region configuration.

## License

This project is provided for learning, demonstration, and experimentation. Use it as a local reference implementation for agent governance patterns and workflow orchestration.
