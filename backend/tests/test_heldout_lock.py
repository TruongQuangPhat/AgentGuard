"""The held-out eval set is locked and must never change (SPEC §12, D094, D106)."""

from app.evals.check import check_set
from app.evals.lock import HELDOUT_DIR, LOCK_PATH, compute_lock


def test_heldout_files_match_the_lock() -> None:
    assert LOCK_PATH.is_file(), "evals/cases/heldout/LOCK.sha256 is missing"
    assert compute_lock() == LOCK_PATH.read_text(
        encoding="utf-8"
    ), "held-out case files changed, or were added or removed, after the lock (D094)"


def test_lock_covers_every_heldout_file() -> None:
    locked = {line.split("  ", 1)[1] for line in LOCK_PATH.read_text(encoding="utf-8").splitlines()}
    on_disk = {p.name for p in HELDOUT_DIR.iterdir() if p.name != LOCK_PATH.name}
    assert locked == on_disk


def test_locked_heldout_set_still_passes_the_check() -> None:
    result = check_set("heldout")
    assert result.ok, result.errors
    assert result.warnings == []
    assert len(result.cases) == 30
