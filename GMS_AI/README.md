# GMS AI — FitCoach First (V1)

GMS AI is the operating layer for building and growing businesses. The first pilot business is FitCoach AI.

## V1 scope
- CEO/Supervisor classifies a business task and delegates it to one specialist.
- Specialist agents prepare plans and recommendations for FitCoach.
- An approval policy flags consequential actions.
- No agent can push code, merge pull requests, send customer messages, publish content, spend money, delete data, or deploy in V1.

## Architecture
`CLI -> LangGraph Supervisor -> Specialist -> Approval Policy -> Report`

Initial specialist roles:
- product: product discovery and roadmap
- developer: implementation plan and proposed code changes
- qa: test strategy and quality review
- marketing: positioning and content plans
- sales: lead qualification and sales workflow

## Setup (Windows PowerShell)
1. Install Python 3.11+.
2. Create and activate a virtual environment:
   `py -3.11 -m venv .venv`
   `.venv\\Scripts\\Activate.ps1`
3. Install dependencies:
   `pip install -r requirements.txt`
4. Copy `.env.example` to `.env` and set your Groq API key.
5. Run:
   `python run.py "بررسی کن برای افزایش فروش FitCoach چه کارهایی باید انجام دهیم"`

## Environment
- `GROQ_API_KEY`: required
- `GROQ_MODEL`: optional; defaults to `llama-3.3-70b-versatile`

Never commit `.env` or API keys.

## Important boundaries
This V1 is an orchestration prototype, not a continuously running company and not an autonomous production deployment system. It produces plans and flags approvals. Real integrations (GitHub write access, Telegram outreach, payment, publishing, hosting) must be implemented as separate least-privilege tools with server-side approval checks and audit logs.

## Next milestones
1. Add persistent task history and audit logs.
2. Add read-only FitCoach repository analysis.
3. Add a sandboxed developer workflow that creates proposed changes on a separate branch.
4. Add QA execution in CI.
5. Add human-approved GitHub pull request creation/merge.
6. Add sales CRM and approved outreach.
