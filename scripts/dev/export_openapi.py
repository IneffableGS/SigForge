"""Export the FastAPI OpenAPI schema to frontend/openapi.json.

Used to generate frontend request-body types (`npm run gen:api` in frontend/):
    python scripts/dev/export_openapi.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))
# The app loads config/ relative to the working directory; CI runs this from frontend/.
os.chdir(ROOT)

from tests.characterization._surface import _build_app  # noqa: E402

OUT = ROOT / "frontend" / "openapi.json"


def main() -> int:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        schema = _build_app(Path(td)).openapi()
    # LF on every platform so the CI drift check is byte-stable.
    OUT.write_text(json.dumps(schema, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    # Versions go to stdout only (never into the JSON) so a CI drift failure is diagnosable.
    print(f"fastapi=={version('fastapi')} pydantic=={version('pydantic')}")
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
