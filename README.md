# AgentTree

AgentTree is a transactional governance framework for multi-agent AI systems. It routes protected tool calls through a trusted gateway, stages approved effects, and only commits them after policy and completion checks pass.

The project models a customer-transaction workflow using a coordinator and specialized Order and Account workers. Each branch records its effects, validates task completion, and contains unsafe or out-of-scope work without disrupting the rest of the workflow. A live dashboard visualizes the hierarchy, policy decisions, staged changes, and committed business state.

```mermaid
flowchart LR
    C[Coordinator] -->|delegate| W[Worker branch]
    W -->|authorize| G[Trusted gateway]
    G -->|stage approved effects| J[(Transaction journal)]
    J -->|validate completion| S[Supervisor]
    S -->|commit| B[(Business state)]
    S -.->|abort isolated branch| X[Contain violation]
```

AgentTree supports both an Amazon Bedrock-backed live demo and a deterministic no-AWS path for reproducible local validation and presentations.

## Technology stack

Python/FastAPI coordinates the workflow, React/Vite powers the operational dashboard, and SQLite stores hierarchy and transaction state. Amazon Bedrock provides optional model-driven delegation, with AWS-oriented observability for live runtime tracing.

## Why this project matters

Modern agent systems need role-based authorization, pre-commit checkpoints, isolation of unsafe calls, branch-level observability, and policy enforcement independent of model output. AgentTree explores those controls by treating agent workflows as transactional systems rather than unrestricted tool invocations.

## Value demonstrated

- Protect business state behind server-side policy instead of model instructions.
- Review, commit, or abort worker effects as an explicit transaction.
- Preserve valid branches when another branch violates scope.
- Reproduce the core behavior without cloud access, while retaining an optional live Bedrock path.

## Requirements

- Python 3.11 or newer
- Node.js 22.19 or newer and npm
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

## Model-driven demo configuration

To run the live Bedrock-backed flow, configure AWS credentials in the shell used to start the backend:

```bash
source ./set_aws_creds.sh --session-only
export AWS_REGION=us-east-1
export AWS_BEDROCK_MODEL_ID=amazon.nova-micro-v1:0
```

The selected AWS identity must be allowed to call the configured Bedrock model. Runtime overrides include `AGENTTREE_BASE_URL`, CORS settings, worker timeout/turn limits, and `AGENTTREE_LIVE_DEMO_FALLBACK_ENABLED=false` for fail-fast behavior.

## Scope and limits

- The commit model applies to the local transactional workflow used by the application.
- AgentTree manages processes it launches and enforces the tool calls that pass through its gateway.
- Permission decisions are controlled by server-side policies, not by the model itself.
- The cloud-backed demo depends on valid AWS credentials, model access, and region configuration.

## Prototype status

AgentTree is a reference prototype for learning, demonstrations, and experimentation in agent governance. It is not presented as a production control plane, and this repository does not include a license file.
