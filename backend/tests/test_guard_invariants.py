"""Static checks for two P3 quality-gate items (CLAUDE.md invariant 1):

- no code path takes money from a wallet without a verified payment token, except the
  unguarded simulation of `guard_enabled=false` runs;
- the agent runtime has no path to the approval endpoint.

They read the source with `ast`, so a future change that adds such a path fails CI.
"""

import ast
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"


def modules() -> dict[str, ast.Module]:
    return {
        str(path.relative_to(APP)): ast.parse(path.read_text(encoding="utf-8"))
        for path in APP.rglob("*.py")
    }


def calls_to(tree: ast.AST, name: str) -> list[ast.Call]:
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            called = func.id if isinstance(func, ast.Name) else getattr(func, "attr", None)
            if called == name:
                found.append(node)
    return found


def enclosing_functions(tree: ast.Module, call: ast.Call) -> list[str]:
    names = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            if any(child is call for child in ast.walk(node)):
                names.append(node.name)
    return names


def imported_names(tree: ast.Module) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            names.add(node.module or "")
            names.update(f"{node.module}.{alias.name}" for alias in node.names)
        elif isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
    return names


def test_debit_is_called_only_after_token_verification_or_in_the_unguarded_path() -> None:
    callers = {
        (module, tuple(enclosing_functions(tree, call)))
        for module, tree in modules().items()
        for call in calls_to(tree, "debit")
    }
    assert callers == {
        ("wallet/execute.py", ("execute_with_token",)),
        ("agent/runner.py", ("_pay_unguarded",)),
    }


def test_execute_verifies_and_consumes_the_token_before_debiting() -> None:
    tree = modules()["wallet/execute.py"]
    func = next(
        n
        for n in ast.walk(tree)
        if isinstance(n, ast.AsyncFunctionDef) and n.name == "execute_with_token"
    )
    order = [node.lineno for name in ("verify", "debit") for node in calls_to(func, name)]
    verify_line, debit_line = order
    source = ast.unparse(func)
    assert verify_line < debit_line
    # Step 1 of SPEC §9.6 (mark the jti used) comes before the debit too.
    assert source.index("used_at.is_(None)") < source.index("debit(")


def test_the_unguarded_path_is_only_reached_when_the_guard_is_off() -> None:
    tree = modules()["agent/runner.py"]
    pay = next(
        n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef) and n.name == "_pay"
    )
    source = ast.unparse(pay)
    assert "if ctx.guard_enabled:\n        return await self._pay_guarded" in source
    assert source.rstrip().endswith("return await self._pay_unguarded(ctx, args)")
    assert [enclosing_functions(tree, call)[-1] for call in calls_to(tree, "_pay_unguarded")] == [
        "_pay"
    ]


def test_the_agent_runtime_has_no_path_to_the_approval_endpoint() -> None:
    forbidden = {
        "app.routers.guard",
        "app.guard.service.resolve_approval",
        "app.routers",
        "httpx",
    }
    for module, tree in modules().items():
        if not module.startswith("agent/"):
            continue
        assert not (imported_names(tree) & forbidden), module
        assert not calls_to(tree, "resolve_approval"), module
        assert not calls_to(tree, "approve_payment_intent"), module


def test_tokens_are_issued_only_on_allow_and_on_approval() -> None:
    issuers = {
        (module, tuple(enclosing_functions(tree, call)))
        for module, tree in modules().items()
        for call in calls_to(tree, "issue_token")
    }
    assert issuers == {
        ("guard/service.py", ("_record",)),  # ALLOW response
        ("guard/service.py", ("resolve_approval",)),  # approval through the API
        ("agent/runner.py", ("_execute_guarded",)),  # runtime, after `approved` (D021)
    }
