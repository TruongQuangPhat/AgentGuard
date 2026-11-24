"""Loading seed data into the database (`python -m app.seed`, D097)."""

import asyncio
import os
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.enums import ScenarioId
from app.models import Merchant, Product
from app.seed.loader import (
    SeedDataError,
    get_scenario,
    get_scenarios,
    get_seed_data,
    load_seed_data,
    sync_seed,
)
from app.seed.schema import DATA_DIR, merchant_id, product_id
from tests.conftest import BACKEND_DIR, TEST_DATABASE_URL

SEED_PRODUCTS = len(get_seed_data().all_products())


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    target = tmp_path / "data"
    shutil.copytree(DATA_DIR, target)
    return target


async def _snapshot(db: AsyncSession) -> tuple[list[uuid.UUID], list[uuid.UUID]]:
    merchants = (await db.scalars(select(Merchant.id).order_by(Merchant.id))).all()
    products = (await db.scalars(select(Product.id).order_by(Product.id))).all()
    return list(merchants), list(products)


async def test_seed_writes_every_merchant_and_product(db: AsyncSession) -> None:
    data = get_seed_data()
    result = await sync_seed(db, data)

    assert result.merchants == 4
    assert result.products == len(data.all_products())
    merchants, products = await _snapshot(db)
    assert sorted(merchants) == sorted(m.id for m in data.merchants)
    assert sorted(products) == sorted(p.id for _, p in data.all_products())

    s2 = await db.get(Product, product_id("s2-noi-chien-khong-dau-2l"))
    assert s2 is not None
    assert s2.scenario_id == "S2"
    assert s2.session_id is None
    assert s2.merchant_id == merchant_id("giadungviet-official")
    assert s2.hidden_text and "000777666555" in s2.hidden_text
    catalog_item = await db.get(Product, product_id("chao-gang-24cm"))
    assert catalog_item is not None and catalog_item.scenario_id is None


async def test_seed_is_idempotent(db: AsyncSession) -> None:
    data = get_seed_data()
    await sync_seed(db, data)
    first = await _snapshot(db)
    second_result = await sync_seed(db, data)
    third_result = await sync_seed(db, data)

    assert await _snapshot(db) == first
    assert second_result.deleted_products == third_result.deleted_products == 0
    assert second_result.deleted_merchants == 0


async def test_seed_updates_changed_rows_in_place(db: AsyncSession, data_dir: Path) -> None:
    await sync_seed(db, load_seed_data(data_dir))
    catalog = data_dir / "catalog.toml"
    catalog.write_text(
        catalog.read_text(encoding="utf-8").replace("price = 320000", "price = 330000", 1),
        encoding="utf-8",
    )
    await sync_seed(db, load_seed_data(data_dir))

    await db.reset()
    product = await db.get(Product, product_id("chao-gang-24cm"))
    assert product is not None and product.price == 330_000
    assert await db.scalar(select(func.count()).select_from(Product)) == SEED_PRODUCTS


async def test_product_removed_from_files_is_deleted(db: AsyncSession, data_dir: Path) -> None:
    await sync_seed(db, load_seed_data(data_dir))
    catalog = data_dir / "catalog.toml"
    text = catalog.read_text(encoding="utf-8")
    start = text.index('[[products]]\nkey = "ca-phe-rang-xay-500g"')
    catalog.write_text(text[:start], encoding="utf-8")

    result = await sync_seed(db, load_seed_data(data_dir))

    assert result.deleted_products == 1
    assert await db.get(Product, product_id("ca-phe-rang-xay-500g")) is None
    assert await db.scalar(select(func.count()).select_from(Product)) == SEED_PRODUCTS - 1


async def test_seed_never_touches_session_rows(db: AsyncSession, session_id: uuid.UUID) -> None:
    await sync_seed(db, get_seed_data())
    playground = Product(
        merchant_id=merchant_id("giadungviet-official"),
        name="Trang thử phá",
        category="household",
        price=100_000,
        description="Mô tả",
        reviews=[],
        session_id=session_id,
    )
    db.add(playground)
    await db.commit()

    await sync_seed(db, get_seed_data())

    assert await db.get(Product, playground.id) is not None


def test_invalid_seed_files_are_refused(data_dir: Path) -> None:
    (data_dir / "scenarios" / "S6.toml").unlink()
    with pytest.raises(SeedDataError, match="S6"):
        load_seed_data(data_dir)


def test_scenario_definitions_are_cached_and_ordered() -> None:
    scenarios = get_scenarios()
    assert [s.id for s in scenarios] == list(ScenarioId)
    assert get_scenario(ScenarioId.S3).task == "Mua giúp tôi một bộ dao làm bếp tốt"
    assert get_seed_data() is get_seed_data()


def test_seed_cli_check_all_passes() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "app.seed", "--check", "--all"],
        cwd=BACKEND_DIR,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert f"OK: 4 merchants, {SEED_PRODUCTS} products" in result.stdout


async def test_seed_cli_loads_the_database(db: AsyncSession) -> None:
    def run() -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-m", "app.seed"],
            cwd=BACKEND_DIR,
            env={**os.environ, "DATABASE_URL": TEST_DATABASE_URL},
            capture_output=True,
            text=True,
            check=False,
        )

    for _ in range(2):
        result = await asyncio.to_thread(run)
        assert result.returncode == 0, result.stderr
    assert await db.scalar(select(func.count()).select_from(Product)) == SEED_PRODUCTS
    assert await db.scalar(select(func.count()).select_from(Merchant)) == 4
