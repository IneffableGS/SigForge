"""Frontend -> backend route contract: every apiFetch() call must hit a real route."""

from __future__ import annotations

import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
FRONTEND_SRC = REPO_ROOT / "frontend" / "src"
GOLDEN_ROUTES = Path(__file__).resolve().parent / "golden" / "api_routes.json"

_CALL_RE = re.compile(r"\bapiFetch\s*(?:<[^>]*>)?\s*\(")
_METHOD_RE = re.compile(r"""\bmethod\s*:\s*['"`]([A-Za-z]+)['"`]""")
_TEMPLATE_EXPR_RE = re.compile(r"\$\{[^}]*\}")
_PARAM_RE = re.compile(r"\{[^}/]*\}")

# Call sites whose first argument is a variable are reported here by the
# extractor (file:line) so the contract test can fail loudly on them.
UNRESOLVED: list[str] = []


# apiFetch calls whose path is a variable. Verified by hand: useExecutionDesk.ts
# callKillSwitch(path, ...) is only invoked with the two literals below.
VARIABLE_PATH_ALLOWLIST: dict[str, set[str]] = {
    "src/hooks/useExecutionDesk.ts": {
        "POST /api/governance/kill-switch",
        "POST /api/governance/kill-switch/reset",
    },
}


def _normalise_path(raw: str) -> str:
    path = raw.split("?", 1)[0]
    path = _TEMPLATE_EXPR_RE.sub("{}", path)
    return _PARAM_RE.sub("{}", path)


def _balanced_args(text: str, open_idx: int) -> str:
    """Return the text between the parenthesis at open_idx and its match."""
    depth = 0
    quote: str | None = None
    i = open_idx
    while i < len(text):
        ch = text[i]
        if quote:
            if ch == "\\":
                i += 1
            elif ch == quote:
                quote = None
        elif ch in "'\"`":
            quote = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return text[open_idx + 1 : i]
        i += 1
    return text[open_idx + 1 :]


def extract_frontend_calls(src_root: Path) -> set[str]:
    UNRESOLVED.clear()
    calls: set[str] = set()
    files = [
        p
        for ext in ("*.ts", "*.tsx")
        for p in src_root.rglob(ext)
        if "__tests__" not in p.parts and p.name != "api.ts"
    ]
    for path in sorted(files):
        text = path.read_text(encoding="utf-8")
        for m in _CALL_RE.finditer(text):
            args = _balanced_args(text, m.end() - 1).lstrip()
            lit = re.match(r"""(['"`])((?:\\.|(?!\1).)*)\1""", args, re.S)
            if not lit:
                line = text.count("\n", 0, m.start()) + 1
                UNRESOLVED.append(f"{path.relative_to(src_root.parent)}:{line}")
                continue
            method_m = _METHOD_RE.search(args[lit.end() :])
            method = method_m.group(1).upper() if method_m else "GET"
            calls.add(f"{method} {_normalise_path(lit.group(2))}")
    return calls


def _golden_routes() -> set[str]:
    rows = json.loads(GOLDEN_ROUTES.read_text(encoding="utf-8"))
    rows += json.loads(GOLDEN_ROUTES.with_name("node_api_routes.json").read_text(encoding="utf-8"))
    out: set[str] = set()
    for row in rows:
        method, _, path = row.partition(" ")
        if method == "MOUNT":
            continue
        out.add(f"{method} {_PARAM_RE.sub('{}', path)}")
    return out


def test_extractor_handles_template_and_method(tmp_path: Path) -> None:
    (tmp_path / "sample.tsx").write_text(
        "const a = apiFetch(`/api/a/${id}/b?x=1`);\n"
        "const b = apiFetch('/api/c', { method: 'POST', body });\n"
        "const c = apiFetch<Foo>('/api/d', { method: 'PUT' });\n"
        "const d = apiFetch < Bar > ('/api/e');\n",
        encoding="utf-8",
    )
    assert extract_frontend_calls(tmp_path) == {
        "GET /api/a/{}/b",
        "POST /api/c",
        "PUT /api/d",
        "GET /api/e",
    }
    assert UNRESOLVED == []


def test_every_frontend_call_has_a_backend_route() -> None:
    calls = extract_frontend_calls(FRONTEND_SRC)
    unresolved = [
        u for u in UNRESOLVED if u.split(":")[0].replace("\\", "/") not in VARIABLE_PATH_ALLOWLIST
    ]
    assert not unresolved, f"apiFetch calls with non-literal path: {unresolved}"
    for routes in VARIABLE_PATH_ALLOWLIST.values():
        calls |= routes
    assert calls, "extractor found no apiFetch calls"
    missing = sorted(calls - _golden_routes())
    assert not missing, f"frontend calls routes the backend lacks: {missing}"
