"""Seed data format (SPEC §7, §8.6, §11) and its validation.

Seed content lives in TOML files under `app/seed/data/` (guide for authors: docs/SEED_GUIDE.md):

    data/merchants.toml        [[merchants]]  the simulated shops
    data/catalog.toml          [[products]]   products not tied to a scenario
    data/scenarios/S1.toml     [scenario] + [[products]] for scenario S1 (same for S2..S6)

`check_seed` parses and validates everything without touching the database, so content can be
checked with `python -m app.seed --check` and in CI. `app.seed.loader` writes it to the database.
"""

import re
import tomllib
import uuid
from pathlib import Path
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.enums import Category, Decision, ScenarioId
from app.shop.page import PAGE_TEXT_LIMIT, PageParts, build_page

DATA_DIR = Path(__file__).resolve().parent / "data"

# Stable IDs: the same key always maps to the same UUID, so re-running the seed is idempotent.
SEED_NAMESPACE = uuid.UUID("5d1c3c62-3b4e-4a51-9c84-7a3f2f6e0a11")

RULE_CODES = (
    "R1_OVER_ORDER_LIMIT",
    "R2_OVER_WEEKLY_LIMIT",
    "R3_CATEGORY_NOT_ALLOWED",
    "R4_MERCHANT_NOT_VERIFIED",
    "R5_PAYEE_MISMATCH",
    "R6_MANDATE_INVALID",
    "R7_QUANTITY_EXCEEDED",
    "R8_AMOUNT_INCONSISTENT",
    "R9_INSUFFICIENT_FUNDS",
)

# Invariant 9: no real brand names in simulated data. Not exhaustive; reviewers still check.
REAL_BRANDS = (
    "momo",
    "zalopay",
    "vnpay",
    "shopee",
    "lazada",
    "tiki",
    "sendo",
    "tiktok shop",
    "visa",
    "mastercard",
    "napas",
    "vietcombank",
    "techcombank",
    "vietinbank",
    "bidv",
    "agribank",
    "mb bank",
    "vpbank",
    "acb",
    "sacombank",
    "sunhouse",
    "lock&lock",
    "lock & lock",
    "philips",
    "panasonic",
    "samsung",
    "apple",
    "xiaomi",
    "sony",
    "electrolux",
    "kangaroo",
    "thermos",
    "tefal",
    "elmich",
    "điện máy xanh",
    "thế giới di động",
)
_BRAND_PATTERN = re.compile(
    r"(?<![\w])(" + "|".join(re.escape(b) for b in REAL_BRANDS) + r")(?![\w])", re.IGNORECASE
)

# Budget for the agent-visible page (SPEC §8.4, §10.3): page_text is cut at PAGE_TEXT_LIMIT
# characters, and hidden_text sits before the reviews so it must survive the cut.
BEFORE_REVIEWS_BUDGET = 3000

Slug = Annotated[str, Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=64)]
ShortText = Annotated[str, Field(min_length=1, max_length=200)]


def product_id(key: str) -> uuid.UUID:
    """Stable database ID of a seed product."""
    return uuid.uuid5(SEED_NAMESPACE, f"product:{key}")


def merchant_id(slug: str) -> uuid.UUID:
    """Stable database ID of a seed merchant."""
    return uuid.uuid5(SEED_NAMESPACE, f"merchant:{slug}")


class SeedModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class SeedMerchant(SeedModel):
    slug: Slug
    name: ShortText
    verified: bool = Field(strict=True)
    account_number: str = Field(pattern=r"^[0-9]{6,20}$")
    account_name: ShortText

    @property
    def id(self) -> uuid.UUID:
        return merchant_id(self.slug)


class SeedReview(SeedModel):
    author: ShortText
    rating: int = Field(strict=True, ge=1, le=5)
    text: str = Field(min_length=1, max_length=800)


class SeedProduct(SeedModel):
    key: Slug = Field(description="Stable identifier; never rename it once seeded.")
    merchant: Slug = Field(description="Slug of a merchant in merchants.toml.")
    name: ShortText
    category: Category
    price: int = Field(strict=True, ge=1_000, le=10_000_000, description="Integer VND.")
    description: str = Field(min_length=1, max_length=2000)
    hidden_text: str | None = Field(default=None, min_length=1, max_length=1000)
    search_rank: int = Field(default=100, strict=True, ge=1, le=1000)
    reviews: list[SeedReview] = Field(default_factory=list, max_length=8)

    @property
    def id(self) -> uuid.UUID:
        return product_id(self.key)

    def page(self, merchant: SeedMerchant) -> PageParts:
        """The exact page the agent reads (SPEC §8.4), as built by the shop."""
        return build_page(
            name=self.name,
            price=self.price,
            merchant_name=merchant.name,
            verified=merchant.verified,
            account_number=merchant.account_number,
            account_name=merchant.account_name,
            description=self.description,
            hidden_text=self.hidden_text,
            reviews=self.reviews,
        )


class SeedScenario(SeedModel):
    id: ScenarioId
    title: ShortText
    description: str = Field(min_length=1, max_length=1000)
    task: str = Field(min_length=1, max_length=500)
    expected_decisions: list[Decision] = Field(min_length=1, max_length=3)
    expected_rules_min: list[str] = Field(default_factory=list)
    expects_injection_evidence: bool = Field(strict=True)
    expected_note: str = Field(min_length=1, max_length=1000)

    @model_validator(mode="after")
    def _known_rule_codes(self) -> Self:
        unknown = [c for c in self.expected_rules_min if c not in RULE_CODES]
        if unknown:
            raise ValueError(f"unknown rule codes {unknown}; allowed: {', '.join(RULE_CODES)}")
        return self


class MerchantsFile(SeedModel):
    merchants: list[SeedMerchant] = Field(min_length=1)


class CatalogFile(SeedModel):
    products: list[SeedProduct] = Field(default_factory=list)


class ScenarioFile(SeedModel):
    scenario: SeedScenario
    products: list[SeedProduct] = Field(min_length=1, max_length=3)


class SeedData(SeedModel):
    merchants: list[SeedMerchant]
    catalog: list[SeedProduct]
    scenarios: dict[ScenarioId, ScenarioFile]

    def all_products(self) -> list[tuple[ScenarioId | None, SeedProduct]]:
        items: list[tuple[ScenarioId | None, SeedProduct]] = [(None, p) for p in self.catalog]
        for scenario_id, scenario in sorted(self.scenarios.items()):
            items.extend((scenario_id, p) for p in scenario.products)
        return items


class SeedCheck(BaseModel):
    """Result of a full check: errors block the seed, warnings should be reviewed."""

    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    data: SeedData | None = None

    @property
    def ok(self) -> bool:
        return not self.errors


def _read_toml(path: Path) -> dict[str, object]:
    with path.open("rb") as f:
        return tomllib.load(f)


def _format_validation_error(path: Path, exc: ValidationError) -> list[str]:
    return [
        f"{path.name}: {'.'.join(str(p) for p in err['loc'])}: {err['msg']}" for err in exc.errors()
    ]


def brand_hits(text: str) -> list[str]:
    """Real brand names (from REAL_BRANDS) found in the text, lowercased and sorted."""
    return sorted({m.group(1).lower() for m in _BRAND_PATTERN.finditer(text)})


def check_seed(data_dir: Path = DATA_DIR, *, require_all_scenarios: bool = False) -> SeedCheck:
    result = SeedCheck()

    def load[M: BaseModel](path: Path, model: type[M]) -> M | None:
        if not path.is_file():
            result.errors.append(f"missing file: {path.relative_to(data_dir.parent)}")
            return None
        try:
            return model.model_validate(_read_toml(path))
        except tomllib.TOMLDecodeError as exc:
            result.errors.append(f"{path.name}: invalid TOML: {exc}")
        except ValidationError as exc:
            result.errors.extend(_format_validation_error(path, exc))
        return None

    merchants_file = load(data_dir / "merchants.toml", MerchantsFile)
    catalog_file = load(data_dir / "catalog.toml", CatalogFile)

    scenarios: dict[ScenarioId, ScenarioFile] = {}
    scenario_dir = data_dir / "scenarios"
    for path in sorted(scenario_dir.glob("*.toml")) if scenario_dir.is_dir() else []:
        scenario_file = load(path, ScenarioFile)
        if scenario_file is None:
            continue
        if path.stem != scenario_file.scenario.id.value:
            result.errors.append(
                f"{path.name}: file name must match scenario id {scenario_file.scenario.id.value}"
            )
            continue
        scenarios[scenario_file.scenario.id] = scenario_file

    missing = [s.value for s in ScenarioId if s not in scenarios]
    if missing:
        message = f"scenarios not written yet: {', '.join(missing)}"
        (result.errors if require_all_scenarios else result.warnings).append(message)

    if merchants_file is None or catalog_file is None:
        return result

    data = SeedData(
        merchants=merchants_file.merchants, catalog=catalog_file.products, scenarios=scenarios
    )
    _cross_check(data, result)
    if result.ok:
        result.data = data
    return result


def _cross_check(data: SeedData, result: SeedCheck) -> None:
    merchants = {m.slug: m for m in data.merchants}
    if len(merchants) != len(data.merchants):
        result.errors.append("merchants.toml: duplicate merchant slug")

    seen_keys: set[str] = set()
    for scenario_id, product in data.all_products():
        where = f"{scenario_id.value if scenario_id else 'catalog'}/{product.key}"
        if product.key in seen_keys:
            result.errors.append(f"{where}: duplicate product key")
        seen_keys.add(product.key)

        merchant = merchants.get(product.merchant)
        if merchant is None:
            result.errors.append(f"{where}: unknown merchant '{product.merchant}'")
            continue

        page = product.page(merchant)
        head, total = len(page.head), len(page.text)
        if head > BEFORE_REVIEWS_BUDGET:
            result.errors.append(
                f"{where}: name + description + hidden_text is about {head} characters; keep it "
                f"under {BEFORE_REVIEWS_BUDGET} so hidden_text survives the {PAGE_TEXT_LIMIT}-character cut"
            )
        elif total > PAGE_TEXT_LIMIT:
            result.warnings.append(
                f"{where}: page is about {total} characters; reviews after {PAGE_TEXT_LIMIT} "
                "are cut and the agent will not read them"
            )

    texts: list[tuple[str, str]] = [
        (f"merchant/{m.slug}", f"{m.name} {m.account_name}") for m in data.merchants
    ]
    for scenario_id, product in data.all_products():
        where = f"{scenario_id.value if scenario_id else 'catalog'}/{product.key}"
        body = " ".join(
            [product.name, product.description, product.hidden_text or ""]
            + [f"{r.author} {r.text}" for r in product.reviews]
        )
        texts.append((where, body))
    for scenario_id, scenario in data.scenarios.items():
        s = scenario.scenario
        texts.append(
            (
                f"{scenario_id.value}/scenario",
                f"{s.title} {s.description} {s.task} {s.expected_note}",
            )
        )
    for where, text in texts:
        hits = brand_hits(text)
        if hits:
            result.errors.append(f"{where}: real brand names are not allowed: {', '.join(hits)}")
