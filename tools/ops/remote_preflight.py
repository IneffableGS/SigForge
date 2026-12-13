"""Read-only deployment evidence for HG-AUDIT-1025-13. No network and no deployment authority."""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import re
from pathlib import Path

from starlette.requests import Request
from starlette.responses import Response

from sigforge.api import auth

ROOT = Path(__file__).resolve().parents[2]
_ROUTES = ROOT / "tests/characterization/golden/api_routes.json"
_TEXT = {".js", ".cjs", ".mjs", ".html", ".css", ".json", ".svg"}
_MEDIA = {".woff", ".woff2", ".ttf", ".otf", ".png", ".ico", ".jpg", ".jpeg", ".webp", ".avif"}
_SETTER = re.compile(rb"""\.set\(\s*["']x-api-key["']\s*,\s*""", re.I)
_LITERAL = rb"""(["'])([^"'\\\r\n]{0,256})\1"""


def _setter_type(data: bytes, offset: int) -> str:
    """Recognize only direct literals and the local Vite apiFetch trim pattern; never emit values."""
    argument = data[offset:offset + 300]
    literal = re.match(_LITERAL + rb"\s*\)", argument)
    if not literal:
        variable = re.match(rb"([a-zA-Z_$][\w$]{0,63})\s*\)", argument)
        if not variable:
            return "unknown"
        name = re.escape(variable[1])
        literal = re.search(
            rb"(?<![\w$])" + name + rb"\s*=\s*" + _LITERAL
            + rb"\.trim\(\);\s*function [^)]{1,100}\)\{if\(!" + name + rb"\)return fetch\(",
            data[max(0, offset - 640):offset],
        )
    if not literal:
        return "unknown"
    return "nonempty_literal" if literal[2].strip() else "blank_literal"


async def inspect_reads(routes: list[str]) -> dict:
    """Exercise only the repository middleware. No application or endpoint is instantiated."""
    async def forwarded(_request: Request) -> Response:
        return Response(status_code=204)

    middleware = auth.APIKeyMiddleware(app=None)
    reads = [line.removeprefix("GET ") for line in routes if line.startswith("GET /api/")]
    counts = {"api_gets": len(reads), "anonymous_forwarded": 0, "unauthorized": 0, "unexpected": 0}
    # Retain the route template only, never a URL, query, or runtime request.
    if len(set(reads)) != len(reads) or any("?" in p or "#" in p for p in reads):
        raise ValueError("expected unique route templates without queries")
    decisions = []
    for path in sorted(reads):
        request = Request({"type": "http", "method": "GET", "path": path, "headers": []})
        response = await middleware.dispatch(request, forwarded)
        key = {204: "anonymous_forwarded", 401: "unauthorized"}.get(response.status_code, "unexpected")
        counts[key] += 1
        decisions.append({"template": path, "middleware": key, "owner_review": "PENDING"})
    return {**counts, "routes": decisions}


def inspect_bundle(bundle: Path | None) -> dict:
    """Only inspect deliberately supplied external build output. Never read env files."""
    if bundle is None:
        return {"status": "NOT_RUN"}
    if bundle.is_symlink() or bundle.resolve().is_relative_to(ROOT):
        return {"status": "UNSUPPORTED_LOCATION"}
    if not bundle.is_dir() or not (bundle / "index.html").is_file():
        return {"status": "INCOMPLETE"}

    digest = hashlib.sha256()
    scripts = size = headers = vite = unreviewed = scanned = 0
    setters = {"nonempty_literal": 0, "blank_literal": 0, "unknown": 0}
    index = False
    # Do not follow links, scan source maps or echo values, filenames or matching excerpts.
    def fail(exc: OSError) -> None:
        raise exc

    for directory, dirs, files in os.walk(bundle, onerror=fail):
        base = Path(directory)
        safe_dirs = [name for name in dirs if not name.startswith(".") and not (base / name).is_symlink()
                     and (base / name).resolve() == base.resolve() / name]
        unreviewed += len(dirs) - len(safe_dirs)
        dirs[:] = sorted(safe_dirs)
        for name in sorted(files):
            path = base / name
            suffix = path.suffix.lower()
            if name.startswith(".") or path.is_symlink() or not path.is_file():
                unreviewed += 1
                continue
            if suffix in _MEDIA:
                continue
            if suffix not in _TEXT or path.stat().st_size > 16 * 1024**2:
                unreviewed += 1
                continue
            size += path.stat().st_size
            if size > 128 * 1024**2:
                return {"status": "SIZE_LIMIT"}
            data = path.read_bytes()
            digest.update(path.relative_to(bundle).as_posix().encode("utf-8") + b"\x00")
            digest.update(hashlib.sha256(data).digest())
            scanned += 1
            index |= path == bundle / "index.html" and bool(data)
            scripts += suffix in {".js", ".mjs", ".cjs"} and bool(data)
            headers += b"x-api-key" in data.lower()
            vite += b"VITE_SIGFORGE_API_KEY" in data
            for match in _SETTER.finditer(data):
                setters[_setter_type(data, match.end())] += 1
    status = "REVIEW_REQUIRED" if headers or vite or unreviewed else "NO_MARKERS_OBSERVED"
    return {
        "status": status if scripts and index else "INCOMPLETE",
        "text_assets_sha256": digest.hexdigest(), "scanned_text_files": scanned,
        "header_marker_files": headers, "vite_marker_files": vite, "unreviewed_files": unreviewed,
        "header_setters": setters,
    }


def report(bundle: Path | None) -> dict:
    middleware_source = Path(auth.__file__).resolve()
    if middleware_source != ROOT / "src/sigforge/api/auth.py":
        raise RuntimeError("the loaded middleware belongs to a different checkout")
    raw = _ROUTES.read_bytes()
    routes = json.loads(raw)
    if not isinstance(routes, list) or not routes or not all(isinstance(line, str) for line in routes):
        raise ValueError("invalid route manifest")
    return {
        "verdict": "BLOCKED", "authorizes_deployment": False, "authorizes_orders": False,
        "scope": "OFFLINE_STATIC_BUILD_AND_MIDDLEWARE_ONLY",
        "checklist": "docs/ops/deployment-security-checklist.md",
        "route_manifest_sha256": hashlib.sha256(raw).hexdigest(),
        "middleware_sha256": hashlib.sha256(middleware_source.read_bytes()).hexdigest(),
        "middleware": asyncio.run(inspect_reads(routes)), "bundle": inspect_bundle(bundle),
        "not_verified": [
            "USER_SESSION_AUTH", "PER_ROUTE_ACCESS_REVIEW", "TLS", "SECRET_REMOVAL_AND_ROTATION",
            "APPROVAL_CHAIN", "USER_AUDIT", "GOVERNANCE", "FULL_SUITE",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, help="new isolated build outside the repository")
    try:
        payload = report(parser.parse_args().bundle)
    except (OSError, ValueError, RuntimeError, TypeError, AttributeError) as exc:
        print(json.dumps({"verdict": "BLOCKED", "error": type(exc).__name__, "authorizes_deployment": False}))
        return 1
    print(json.dumps(payload, indent=2))
    return 2  # A local check cannot prove remote hard preconditions.


if __name__ == "__main__":
    raise SystemExit(main())
