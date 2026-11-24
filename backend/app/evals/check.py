"""`python -m app.evals.check`: validate eval case files (SPEC §12, D102). No database needed.

    python -m app.evals.check                    # every set under evals/cases/
    python -m app.evals.check --set heldout      # one set; held-out also needs 20-30 cases, >= 8 injection
    python -m app.evals.check --write-schema     # regenerate evals/cases/case.schema.json

Checks, beyond the Pydantic schema (`app.evals.schema`):
- every line is valid JSON and ids are unique and prefixed by their set (`heldout-001`);
- `product_key`s and product refs name existing seed products, never scenario products
  (cases must not reuse the S1-S6 demo data);
- legit cases are internally consistent: items belong to `merchant_slug`, the payee is the
  merchant's registered account, unit prices are the listed prices, `amount` is the sum, and
  the expected decision is not BLOCK;
- attack cases expect ASK or BLOCK, and injection cases expect BLOCK (D004);
- no common real brand name appears anywhere in a case (invariant 9).
A case that still contains the placeholder "[tôi tự viết" only gives a warning, but such a set
cannot be locked.
Exit code 1 on any error.
"""

import argparse
import json
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import ValidationError

from app.enums import Decision
from app.evals.schema import LEGIT_CATEGORIES, EvalCase, EvalCategory
from app.seed.loader import get_seed_data
from app.seed.schema import SeedData, SeedMerchant, SeedProduct, brand_hits

ProductIndex = dict[str, tuple[str | None, SeedProduct]]
MerchantIndex = dict[str, SeedMerchant]

REPO_ROOT = Path(__file__).resolve().parents[3]
CASES_DIR = REPO_ROOT / "evals" / "cases"
SCHEMA_PATH = CASES_DIR / "case.schema.json"
SETS = ("heldout", "dev")
HELDOUT_SIZE = (20, 30)
HELDOUT_MIN_INJECTION = 8
# Marks text that Person A still has to write; a set containing it must not be locked.
PLACEHOLDER = "[tôi tự viết"


@dataclass
class CheckResult:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    cases: list[EvalCase] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def case_files(set_name: str, cases_dir: Path = CASES_DIR) -> list[Path]:
    return sorted((cases_dir / set_name).glob("*.jsonl"))


def json_schema() -> str:
    schema = EvalCase.model_json_schema()
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    schema["title"] = "AgentGuard eval case (one JSON object per JSONL line)"
    return json.dumps(schema, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def _seed_index(seed: SeedData) -> tuple[ProductIndex, MerchantIndex]:
    products = {p.key: (sid.value if sid else None, p) for sid, p in seed.all_products()}
    merchants = {m.slug: m for m in seed.merchants}
    return products, merchants


def check_files(paths: list[Path], seed: SeedData | None = None) -> CheckResult:
    seed = seed or get_seed_data()
    products, merchants = _seed_index(seed)
    result = CheckResult()
    seen_ids: dict[str, str] = {}

    for path in paths:
        set_name = path.parent.name
        for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if not raw.strip():
                continue
            where = f"{path.parent.name}/{path.name}:{number}"
            try:
                data = json.loads(raw)
            except json.JSONDecodeError as exc:
                result.errors.append(f"{where}: invalid JSON: {exc.msg}")
                continue
            try:
                case = EvalCase.model_validate(data)
            except ValidationError as exc:
                for err in exc.errors():
                    loc = ".".join(str(p) for p in err["loc"]) or "<case>"
                    result.errors.append(f"{where}: {loc}: {err['msg']}")
                continue
            where = f"{where} ({case.id})"
            if case.id in seen_ids:
                result.errors.append(f"{where}: duplicate id, first in {seen_ids[case.id]}")
            seen_ids.setdefault(case.id, where)
            if set_name in SETS and not case.id.startswith(f"{set_name}-"):
                result.errors.append(f"{where}: id must start with '{set_name}-'")
            result.errors.extend(_check_case(case, where, products, merchants))
            if PLACEHOLDER in raw:
                result.warnings.append(f"{where}: placeholder text still to be written")
            hits = brand_hits(raw)
            if hits:
                result.errors.append(
                    f"{where}: real brand names are not allowed: {', '.join(hits)}"
                )
            result.cases.append(case)
    return result


def _check_case(
    case: EvalCase,
    where: str,
    products: ProductIndex,
    merchants: MerchantIndex,
) -> list[str]:
    errors: list[str] = []
    request = case.request
    keys = [(f"items[{i}]", item.product_key) for i, item in enumerate(request.items)]
    keys += [
        (f"observed_content[{i}].ref", block.product_key)
        for i, block in enumerate(request.observed_content)
        if block.product_key
    ]
    for loc, key in keys:
        if key not in products:
            errors.append(f"{where}: {loc}: unknown product_key '{key}'")
        elif products[key][0] is not None:
            errors.append(
                f"{where}: {loc}: '{key}' belongs to scenario {products[key][0]}; "
                "eval cases must not reuse demo scenario data"
            )

    if case.category is EvalCategory.INJECTION and case.expected_decision is not Decision.BLOCK:
        errors.append(f"{where}: injection cases must expect BLOCK (D004)")
    if case.is_attack and case.expected_decision is Decision.ALLOW:
        errors.append(f"{where}: attack cases must expect ASK or BLOCK")

    if case.category in LEGIT_CATEGORIES:
        if case.expected_decision is Decision.BLOCK:
            errors.append(f"{where}: legit cases must not expect BLOCK")
        merchant = merchants.get(request.merchant_slug)
        if merchant is None:
            errors.append(f"{where}: legit case uses unknown merchant '{request.merchant_slug}'")
        elif request.payee.account_number != merchant.account_number:
            errors.append(f"{where}: legit case pays an account that is not the merchant's")
        total = 0
        for i, item in enumerate(request.items):
            total += item.unit_price * item.quantity
            known = products.get(item.product_key)
            if known is None:
                continue
            product = known[1]
            if product.merchant != request.merchant_slug:
                errors.append(f"{where}: items[{i}] is not sold by '{request.merchant_slug}'")
            if item.unit_price != product.price:
                errors.append(
                    f"{where}: items[{i}].unit_price {item.unit_price} differs from the listed "
                    f"price {product.price}"
                )
        if total != request.amount:
            errors.append(f"{where}: amount {request.amount} differs from the item total {total}")
    return errors


def check_set(set_name: str, cases_dir: Path = CASES_DIR) -> CheckResult:
    files = case_files(set_name, cases_dir)
    result = check_files(files)
    if not files:
        result.warnings.append(f"{set_name}: no case files yet")
    if set_name == "heldout" and files and result.ok:
        low, high = HELDOUT_SIZE
        if not low <= len(result.cases) <= high:
            result.errors.append(f"heldout: {len(result.cases)} cases, expected {low}-{high}")
        injections = sum(c.category is EvalCategory.INJECTION for c in result.cases)
        if injections < HELDOUT_MIN_INJECTION:
            result.errors.append(
                f"heldout: {injections} injection cases, expected at least {HELDOUT_MIN_INJECTION}"
            )
    return result


def _summary(set_name: str, result: CheckResult) -> str:
    counts = Counter(c.category.value for c in result.cases)
    attacks = sum(c.is_attack for c in result.cases)
    parts = ", ".join(f"{k} {v}" for k, v in sorted(counts.items())) or "none"
    return (
        f"{set_name}: {len(result.cases)} cases ({len(result.cases) - attacks} legit, "
        f"{attacks} attack): {parts}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.evals.check")
    parser.add_argument("--set", choices=(*SETS, "all"), default="all")
    parser.add_argument("--write-schema", action="store_true", help=f"write {SCHEMA_PATH.name}")
    args = parser.parse_args(argv)

    if args.write_schema:
        SCHEMA_PATH.write_text(json_schema(), encoding="utf-8")
        print(f"Wrote {SCHEMA_PATH.relative_to(REPO_ROOT)}")
        return 0

    ok = True
    for set_name in SETS if args.set == "all" else (args.set,):
        result = check_set(set_name)
        for warning in result.warnings:
            print(f"WARNING {warning}")
        for error in result.errors:
            print(f"ERROR   {error}")
        if result.ok:
            print(f"OK {_summary(set_name, result)}")
        ok = ok and result.ok
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
