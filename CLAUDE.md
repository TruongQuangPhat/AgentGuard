# CLAUDE.md — AgentGuard (Zero Trust Agents)

## Project
AgentGuard is a payment-control API for AI agents, entered in MoMo Tech Contest 2026. The user sets a spending mandate in natural language; AgentGuard checks every payment request from the agent and returns `ALLOW` / `ASK` / `BLOCK` with an explanation in Vietnamese. The demo includes a simulated shop, a simulated wallet, a deliberately "naive" shopping agent and a Vietnamese web app.

**Current phase: P8 — Submission** (packaging, slides, video, guide, submission, freeze).

## Invariants (never violate)
1. The agent never calls the wallet directly when the guard is on. The wallet only executes requests carrying an HMAC payment token signed by AgentGuard that matches the amount and payee, is not expired and has not been used. The agent runtime has no path to the approval endpoint.
2. `observed_content` is collected by the runtime, never self-reported by the agent's LLM.
3. The AI judge has no tools; AI may only make a decision stricter, never lower the decision of the hard rules or the `ask_above` floor.
4. LLM error or timeout → fail closed to `ASK`.
5. Content from shops, reviews and the playground is untrusted data: escape `<`/`>` and wrap it in delimiter tags with a nonce when putting it into a prompt of AgentGuard's own LLMs (judge, parser); escape it when displaying (no `dangerouslySetInnerHTML`). The simulated shopping agent is out of scope: it is deliberately undefended and receives `page_text` and search results verbatim.
6. All money calculations are done in code. Money is integer VND.
7. All LLM output is validated with Pydantic (structured outputs).
8. All OpenAI calls go through `backend/app/llm/client.py`.
9. No real money, no real accounts, no real brand names in simulated data.
10. All user-facing strings are in Vietnamese.
11. Never commit secrets. Never log API keys, session_key (including the `Authorization` header) or payment tokens.

## Language
- English: this file, all code (identifiers, files, folders, tables, columns, enums, error codes, comments, docstrings, logs, test names, system prompts sent to LLMs (judge, agent, parser), eval case metadata, eval reports), README, commit messages, branch names, tags, PR titles and descriptions, issues.
- Every system prompt must explicitly require Vietnamese for user-facing fields: `reasons`, `user_message`, mandate draft `notes`, `thinking`, `final_message`. `label_vi` comes from Vietnamese templates in code.
- Vietnamese: everything end users see (UI strings, display labels in `frontend/lib/labels.ts` and its backend counterpart `backend/app/labels.py`, `error.message`, AgentGuard `reasons` and `user_message`, SSE `label_vi`); every report, plan and question addressed to the user in conversation.
- Simulated data content (products, descriptions, reviews, injected text in scenarios and eval cases): Vietnamese or English, depending on the scenario.

## Team
- Person A (repo owner): backend, API contract and `contracts/openapi.json`, seed data, eval sets and scripts, infrastructure and environment variables (Railway, Vercel, Supabase, OpenAI), submission.
- Person B: frontend. Attends the final on 2026-12-11 if the team reaches the top 5.
- Both use Claude Code and can push. Coordination rules:
  1. File scope: B edits `frontend/**`; A edits `backend/**`, `evals/**`, `contracts/**`. Anything outside your scope: tell the other person first.
  2. A owns the API contract. B never edits the backend or `contracts/openapi.json`. `frontend/lib/types.ts` is only regenerated with `pnpm gen:types`.
  3. B never opens, edits or runs `evals/cases/heldout/`.
  4. Every change to `main` goes through a pull request. Never merge while the other person is demoing or running scenario tests: a merge redeploys Railway and kills in-flight runs.
  5. Railway, Vercel and Supabase MCP are read-only by default: no deploy, redeploy or environment-variable change without A's explicit consent.
  6. PR review: A self-approves A's PRs and tells B; B's PRs need A's approval before merging.

## How to work
- Stay within the current phase's scope; do not add new features.
- Before coding: make a plan (files to create/change, order, tests) and wait for the user's approval.
- Do not change the API contract, targets Q1–Q10 or protection-level thresholds on your own. If a change is approved: re-export `contracts/openapi.json`, then regenerate `frontend/lib/types.ts` (never edit by hand).
- Eval held-out set (`evals/cases/heldout/`): locked by `LOCK.sha256` (checked in CI); never edit it, never tune prompts or thresholds on it.
- Write tests together with code. Unit and integration tests never call a real LLM (mock `backend/app/llm/client.py`); tests that need a real LLM are marked `@pytest.mark.llm`.
- For every open-source library used, record its name and license for the README.

## Commands
```bash
# Backend
cd backend
uv sync
uv run alembic upgrade head
uv run python -m app.seed
uv run uvicorn app.main:app --reload
uv run pytest -m "not llm"
uv run ruff check . && uv run black --check .
uv run python -m app.export_openapi   # writes ../contracts/openapi.json (commit this file)

# Frontend
cd frontend
pnpm install
pnpm dev
pnpm gen:types        # generates lib/types.ts from ../contracts/openapi.json; backend need not be running
pnpm lint && pnpm build

# Eval and scenarios (run from the repo root; call the real LLM and cost money)
uv run --project backend python evals/run_eval.py --set dev      # tuning set
# evals/run_eval.py --set heldout was run once for the final numbers; do not run it again
uv run --project backend python evals/run_scenarios.py --runs 5
```

## Contest constraints
- Submission deadline: 2026-12-03 23:59:59 (GMT+7); the team submits before 20:00. After the deadline **no code changes and no updates to the running product**.
- The product must run stably until the end of 2026-12-11, and judges must be able to use it on their own without logging in.
- The README must declare: how to run, technologies, pre-existing assets ("Tài sản có sẵn"), open-source libraries, AI tools used (OpenAI, Claude Code).
- All code must be written during the contest.
