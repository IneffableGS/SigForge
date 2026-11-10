"""Regenerate tests/characterization/golden/*.json.

Run only when the CLI/HTTP surface is changed on purpose, then review the diff:
    python scripts/dev/regen_characterization_golden.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))
# The app loads config/ relative to the working directory; CI runs this from frontend/.
os.chdir(ROOT)

from tests.characterization._surface import api_routes, cli_commands, probe_get_endpoints  # noqa: E402
# The probe must see what the tests see: no developer secrets (a configured Binance key would make
# routes such as /api/binance/leverage-brackets answer from a real signed read).
from tests.conftest import scrubbed_dotenv_secrets  # noqa: E402

GOLDEN = ROOT / "tests" / "characterization" / "golden"


def _write(name: str, payload: object) -> None:
    # LF on every platform: golden files are compared byte-for-byte (-text).
    GOLDEN.joinpath(name).write_text(
        json.dumps(payload, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    print(f"wrote {GOLDEN / name}")


def main() -> int:
    GOLDEN.mkdir(parents=True, exist_ok=True)
    _write("cli_commands.json", cli_commands())
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        _write("api_routes.json", api_routes(Path(td)))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td, scrubbed_dotenv_secrets():
        _write("api_get_probe.json", probe_get_endpoints(Path(td)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
