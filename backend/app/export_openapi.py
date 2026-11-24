"""Write the OpenAPI contract to `contracts/openapi.json` (SPEC §8).

Usage (from `backend/`): `uv run python -m app.export_openapi`
The output is deterministic (sorted keys) so CI can detect drift with `git diff --exit-code`.
"""

import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI

CONTRACT_PATH = Path(__file__).resolve().parents[2] / "contracts" / "openapi.json"


def render_openapi(app: FastAPI) -> str:
    spec: dict[str, Any] = app.openapi()
    return json.dumps(spec, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main() -> None:
    from app.main import app

    CONTRACT_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONTRACT_PATH.write_text(render_openapi(app), encoding="utf-8")
    print(f"Wrote {CONTRACT_PATH}")


if __name__ == "__main__":
    main()
