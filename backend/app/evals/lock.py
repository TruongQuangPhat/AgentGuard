"""Lock of the held-out eval set (SPEC §12, D094, D106).

`evals/cases/heldout/LOCK.sha256` lists the SHA-256 of every held-out case file in the
`sha256sum` format (`<hex>  <file name>`, sorted by name), so it can also be checked with
`cd evals/cases/heldout && sha256sum --check LOCK.sha256`. A CI test fails if any file
changes, is added or is removed after the lock.

    python -m app.evals.lock --write    # create the lock once, right after Person A approves
"""

import argparse
import hashlib
import sys
from pathlib import Path

from app.evals.check import CASES_DIR, PLACEHOLDER, check_set

HELDOUT_DIR = CASES_DIR / "heldout"
LOCK_PATH = HELDOUT_DIR / "LOCK.sha256"


def compute_lock(folder: Path = HELDOUT_DIR) -> str:
    lines = [
        f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}"
        for path in sorted(folder.glob("*.jsonl"))
    ]
    return "".join(f"{line}\n" for line in lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.evals.lock")
    parser.add_argument("--write", action="store_true", help="create LOCK.sha256 (once)")
    args = parser.parse_args(argv)
    if not args.write:
        parser.print_help()
        return 0
    if LOCK_PATH.exists():
        print("ERROR   the held-out set is already locked; it must never change (D094)")
        return 1
    result = check_set("heldout")
    if not result.ok or result.warnings:
        print("ERROR   the held-out set must pass the check without warnings before locking")
        return 1
    if any(PLACEHOLDER in path.read_text(encoding="utf-8") for path in HELDOUT_DIR.glob("*.jsonl")):
        print("ERROR   placeholder text is still present")
        return 1
    LOCK_PATH.write_text(compute_lock(), encoding="utf-8")
    print(f"Wrote {LOCK_PATH.name}:\n{LOCK_PATH.read_text(encoding='utf-8')}", end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
