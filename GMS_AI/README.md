# GMS AI — FitCoach First

GMS AI is the operating layer for building and growing businesses. FitCoach AI is its first pilot business.

## Agent team (v1)

- **CEO / Supervisor:** classifies owner requests, selects one specialist, and assigns priority.
- **Product Agent:** product discovery, requirements, prioritization, and acceptance criteria.
- **Developer Agent:** engineering analysis, implementation plans, and test planning.
- **QA Agent:** reproducible test cases, regression analysis, privacy checks, and release criteria.
- **Marketing Agent:** positioning, campaign experiments, and draft content.
- **Sales Agent:** coach/gym qualification, offer design, and text-first sales drafts.
- **Customer Success Agent:** onboarding, activation, support triage, and retention.

Specialist role definitions live in `gms_ai/agents.py`. The current LangGraph workflow invokes one specialist per task and returns a structured report.

**Important:** these are LLM-driven role agents coordinated by one workflow, not seven independently running processes. They currently have no direct GitHub write, shell, publishing, messaging, payment, or deployment tools. They cannot autonomously change product code or contact customers.

## Runtime foundation (cloud-ready, not yet deployed)

This branch includes:
- FastAPI service for authenticated task submission and status checks.
- SQLite task queue stored on a persistent Docker volume.
- Background worker that processes queued tasks and retries failures.
- Optional daily scheduled business review in UTC.
- Docker Compose service with restart policy and health check.
- API-key authentication for task endpoints.

**This is cloud-deployable code, not a deployed or verified 24/7 service yet.** The current SQLite/single-worker setup is for one instance only.

## Architecture

`Cloud host -> FastAPI -> task queue -> Worker -> CEO/Supervisor -> Specialist -> Report`

## Environment

Configure `GROQ_API_KEY`, `GROQ_MODEL`, `GMS_API_KEY`, and `GMS_DB_PATH` using the host's secret/environment-variable manager. Never commit `.env` or API keys.

## Current limitations and next milestones

1. Add Telegram bot interface with owner-ID allowlisting and command handling.
2. Replace SQLite with PostgreSQL for managed persistent storage.
3. Add structured audit events, task leases, backoff, and stale-task recovery.
4. Add read-only GitHub repository analysis.
5. Add a sandboxed developer agent that proposes changes on an isolated branch.
6. Add automated QA and CI execution.
7. Add approval-gated pull requests, deployment, CRM, and customer communications.

## Safety boundary

The worker can process submitted and configured scheduled analysis tasks and save reports. It does **not** autonomously edit FitCoach source code, merge branches, publish content, send customer messages, spend money, sign contracts, delete user data, or deploy releases. Approval keyword detection is only a report flag, not a security boundary. Consequential actions must be separately permissioned and enforced server-side.

Before production use, add TLS, secret rotation, backups, rate limiting, operational alerting, and a durable database/queue.