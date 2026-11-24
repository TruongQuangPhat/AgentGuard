"""`python -m app.seed`: load seed data (merchants, products) into the database. Idempotent.

Run by the Railway pre-deploy command after the migrations. The files must pass the full
check (all six scenarios), otherwise nothing is written and the exit code is 1.

`python -m app.seed --check [--all]` only validates the TOML files in `app/seed/data/`
(no database needed); `--all` also requires all six scenarios. Exit code 1 on errors.
"""

import argparse
import asyncio
import logging
import sys

from app.db import dispose_engine, get_sessionmaker
from app.log_config import configure_logging
from app.seed.loader import SeedDataError, load_seed_data, sync_seed
from app.seed.schema import check_seed

logger = logging.getLogger("app.seed")


async def run_seed() -> int:
    try:
        data = load_seed_data()
    except SeedDataError as exc:
        logger.error("Seed data is invalid, nothing written: %s", exc)
        return 1
    try:
        async with get_sessionmaker()() as db:
            await sync_seed(db, data)
    finally:
        await dispose_engine()
    return 0


def run_check(require_all: bool) -> int:
    result = check_seed(require_all_scenarios=require_all)
    for warning in result.warnings:
        print(f"WARNING {warning}")
    for error in result.errors:
        print(f"ERROR   {error}")
    if result.data is not None:
        products = result.data.all_products()
        print(
            f"OK: {len(result.data.merchants)} merchants, {len(products)} products, "
            f"scenarios: {', '.join(s.value for s in sorted(result.data.scenarios)) or 'none'}"
        )
    return 0 if result.ok else 1


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.seed")
    parser.add_argument("--check", action="store_true", help="validate seed files only")
    parser.add_argument("--all", action="store_true", help="with --check: require S1..S6")
    args = parser.parse_args()
    if args.check:
        sys.exit(run_check(args.all))
    configure_logging("INFO")
    sys.exit(asyncio.run(run_seed()))


if __name__ == "__main__":
    main()
