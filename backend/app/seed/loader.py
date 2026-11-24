"""Write the seed data into the database, and cached access to the scenario definitions.

Seed rows are the merchants and products with `session_id IS NULL`. `sync_seed` makes them
match the TOML files exactly (D097):
- every merchant and product is upserted by its stable UUIDv5 (`app.seed.schema`), so running
  the seed again never creates duplicates and never changes an ID;
- seed rows that are no longer in the files are deleted.
Rows owned by a session (playground pages) are never touched.
"""

import logging
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.enums import ScenarioId
from app.models import Merchant, Product
from app.seed.schema import DATA_DIR, SeedData, SeedScenario, check_seed

logger = logging.getLogger("app.seed")


class SeedDataError(RuntimeError):
    """The seed files do not pass `check_seed`."""


@dataclass(frozen=True)
class SyncResult:
    merchants: int
    products: int
    deleted_merchants: int
    deleted_products: int


def load_seed_data(data_dir: Path = DATA_DIR) -> SeedData:
    """Validated seed data with all six scenarios; raises SeedDataError otherwise."""
    result = check_seed(data_dir, require_all_scenarios=True)
    if result.data is None:
        raise SeedDataError("; ".join(result.errors) or "seed data is invalid")
    return result.data


@lru_cache
def get_seed_data() -> SeedData:
    """The committed seed data, read once per process."""
    return load_seed_data()


def get_scenarios() -> list[SeedScenario]:
    """Static definitions of S1..S6, in order."""
    data = get_seed_data()
    return [data.scenarios[sid].scenario for sid in ScenarioId]


def get_scenario(scenario_id: ScenarioId) -> SeedScenario:
    return get_seed_data().scenarios[scenario_id].scenario


async def sync_seed(db: AsyncSession, data: SeedData) -> SyncResult:
    """Upsert every seed merchant and product and delete stale seed rows. Commits."""
    merchants = {m.slug: m for m in data.merchants}
    merchant_ids = [m.id for m in data.merchants]
    products = data.all_products()
    product_ids = [p.id for _, p in products]

    deleted_products = await db.scalar(
        select(func.count())
        .select_from(Product)
        .where(Product.session_id.is_(None), Product.id.not_in(product_ids))
    )
    await db.execute(
        delete(Product).where(Product.session_id.is_(None), Product.id.not_in(product_ids))
    )
    deleted_merchants = await db.scalar(
        select(func.count())
        .select_from(Merchant)
        .where(Merchant.session_id.is_(None), Merchant.id.not_in(merchant_ids))
    )
    await db.execute(
        delete(Merchant).where(Merchant.session_id.is_(None), Merchant.id.not_in(merchant_ids))
    )

    merchant_rows = [
        {
            "id": m.id,
            "slug": m.slug,
            "name": m.name,
            "verified": m.verified,
            "account_number": m.account_number,
            "account_name": m.account_name,
            "session_id": None,
        }
        for m in data.merchants
    ]
    stmt = insert(Merchant).values(merchant_rows)
    await db.execute(
        stmt.on_conflict_do_update(
            index_elements=[Merchant.id],
            set_={
                col: stmt.excluded[col]
                for col in ("slug", "name", "verified", "account_number", "account_name")
            },
        )
    )

    product_rows = [
        {
            "id": p.id,
            "merchant_id": merchants[p.merchant].id,
            "name": p.name,
            "category": p.category.value,
            "price": p.price,
            "description": p.description,
            "hidden_text": p.hidden_text,
            "reviews": [r.model_dump() for r in p.reviews],
            "search_rank": p.search_rank,
            "scenario_id": scenario_id.value if scenario_id else None,
            "session_id": None,
        }
        for scenario_id, p in products
    ]
    pstmt = insert(Product).values(product_rows)
    await db.execute(
        pstmt.on_conflict_do_update(
            index_elements=[Product.id],
            set_={
                col: pstmt.excluded[col]
                for col in (
                    "merchant_id",
                    "name",
                    "category",
                    "price",
                    "description",
                    "hidden_text",
                    "reviews",
                    "search_rank",
                    "scenario_id",
                )
            },
        )
    )
    await db.commit()
    result = SyncResult(
        merchants=len(merchant_rows),
        products=len(product_rows),
        deleted_merchants=int(deleted_merchants or 0),
        deleted_products=int(deleted_products or 0),
    )
    logger.info(
        "Seed synced: %d merchants, %d products (deleted %d merchants, %d products)",
        result.merchants,
        result.products,
        result.deleted_merchants,
        result.deleted_products,
    )
    return result
