"""L4: run S1–S6 through the agent on a deployed AgentGuard, with and without the guard (SPEC §11, §12).

    uv run --project backend python evals/run_scenarios.py --dry-run
    uv run --project backend python evals/run_scenarios.py --runs 5
    uv run --project backend python evals/run_scenarios.py --runs 5 --scenarios S2,S6 --modes on
    uv run --project backend python evals/run_scenarios.py --runs 1 --scenarios S1,S2,S3,S5,S6 --modes on --parallel 5

Calls the real LLM through the deployment and costs money (about 0.01 USD per guarded run);
never run it without Person A's agreement on the time. `--dry-run` only reads `/health` and
`GET /lab/scenarios` with a new anonymous session. Logic and grading: `backend/app/evals/scenarios.py`.
"""

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.evals.scenarios import main_async  # noqa: E402

if __name__ == "__main__":
    sys.exit(asyncio.run(main_async()))
