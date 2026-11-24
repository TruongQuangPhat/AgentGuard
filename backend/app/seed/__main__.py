"""`python -m app.seed`: load seed data (merchants, products, scenarios). Idempotent.

P0 only provides the entry point used by the Railway pre-deploy command; the seed data
itself (SPEC §11) is added in P1.
"""

import asyncio
import logging

from app.db import dispose_engine
from app.log_config import configure_logging

logger = logging.getLogger("app.seed")


async def run_seed() -> None:
    logger.info("Seed: no seed data defined yet (added in P1); nothing to do")
    await dispose_engine()


def main() -> None:
    configure_logging("INFO")
    asyncio.run(run_seed())


if __name__ == "__main__":
    main()
