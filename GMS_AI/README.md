# GMS AI — FitCoach First

GMS AI is the operating layer for building and growing businesses. FitCoach AI is its first pilot business.

## Runtime foundation (24/7 cloud-ready)

This branch now includes a first persistent runtime foundation:
- FastAPI service for authenticated task submission and status checks.
- SQLite task queue stored on a persistent Docker volume.
- Background worker that processes queued tasks and retries failures (up to the configured attempt count).
- Optional daily scheduled business review in UTC.
- Docker Compose service with restart policy and health check.
- API-key authentication for task endpoints.

**This is cloud-deployable code, not a deployed or verified 24/7 service yet.** It becomes continuously available only after deployment to a cloud host with persistent storage and restart monitoring. Do not scale this initial SQLite/single-worker setup to multiple replicas.

## Architecture

`Cloud host -> Docker container -> FastAPI -> SQLite task queue -> Worker -> LangGraph Supervisor -> Specialist -> Report`

Current specialist roles: product, developer, qa, marketing, sales.

## Run locally (Windows PowerShell)

1. Install Python 3.11+ and Docker Desktop.
2. Open PowerShell in this `GMS_AI` directory.
3. Copy `.env.example` to `.env`.
4. Set `GROQ_API_KEY` and replace `GMS_API_KEY` with a random secret of at least 32 characters. Never paste secrets into chat or commit `.env`.
5. Start the service:

```powershell
docker compose up --build -d
docker compose logs -f
```

Health check: `http://localhost:8000/health`

Submit a task (PowerShell):

```powershell
$headers = @{ "X-GMS-API-Key" = "YOUR_GMS_API_KEY" }
$body = @{ task = "Analyze the FitCoach onboarding flow and propose the highest-impact improvements." } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://localhost:8000/tasks -Headers $headers -ContentType "application/json" -Body $body
```

Use the returned `task_id` to check `GET /tasks/{task_id}`. List recent tasks with `GET /tasks`.

## Cloud deployment

Deploy this directory as a single Docker service on a cloud VM/container host:
- Attach persistent storage at `/data`.
- Configure all variables from `.env.example` as platform secrets/environment variables.
- Expose port 8000 behind HTTPS.
- Keep one replica for this SQLite queue.
- Enable automatic restart and provider health monitoring.
- Back up the persistent volume.

The laptop does not need to stay on after cloud deployment. A free-tier host may sleep, stop, or have storage limits; choose an always-on plan for reliable 24/7 operation.

## Autonomy and safety boundary

The worker can independently run submitted and scheduled analysis tasks and save reports. This version does **not** autonomously edit FitCoach source code, merge branches, publish content, send customer messages, spend money, sign contracts, delete user data, or deploy releases. Keyword-based approval flags in the original graph are not a security boundary. These capabilities must be added as separately permissioned server-side tools, with audit logs, sandboxing, and explicit approval for consequential actions.

The API key protects task endpoints but is not a full enterprise security system. Add TLS, secret rotation, backups, rate limiting, and operational alerting before production use.

## Current limitations / next milestones

1. Add PostgreSQL and a durable queue for multi-worker scale.
2. Add structured audit events, task leases, backoff, and stale-task recovery.
3. Add read-only GitHub repository analysis.
4. Add a sandboxed developer agent that proposes changes on an isolated branch.
5. Add automated QA and CI execution.
6. Add approval-gated pull requests, deployment, CRM, and customer communications.
7. Add Telegram operations dashboard and alerting.

Never commit `.env` or API keys.
