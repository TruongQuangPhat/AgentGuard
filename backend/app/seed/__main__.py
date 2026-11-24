"""`python -m app.seed`: load seed data (merchants, products, scenarios). Idempotent.

`python -m app.seed --check [--all]` only validates the TOML files in `app/seed/data/`
(no database needed); `--all` also requires all six scenarios. Exit code 1 on errors.

P0 provides the entry point used by the Railway pre-deploy command and the format check;
writing the seed data into the database is added in P1.
"""

import argparse
import asyncio
import logging
import sys

from app.db import dispose_engine
from app.log_config import configure_logging
from app.seed.schema import check_seed

logger = logging.getLogger("app.seed")


async def run_seed() -> None:
    logger.info("Seed: loading into the database is added in P1; nothing to do")
    await dispose_engine()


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
    asyncio.run(run_seed())


if __name__ == "__main__":
    main()
