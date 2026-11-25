"""Run the eval set through the production AgentGuard pipeline (SPEC §12).

    uv run --project backend python evals/run_eval.py --set dev [--judge dry-run] [--repeat 2]

The held-out set is refused unless the run is confirmed as final (P7); see
`backend/app/evals/runner.py`. Needs a local, disposable database in DATABASE_URL.
"""

import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND))
os.chdir(BACKEND)  # settings read backend/.env relative to the working directory

from app.evals.runner import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
