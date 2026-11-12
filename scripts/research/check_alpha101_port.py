"""Re-derive the ported formulaic alphas from a text of the paper's appendix and compare (research tooling).

``src/sigforge/layer2_factor/alpha101.py`` holds the expressions the transpiler produced from Appendix A of
Kakushadze (2016), "101 Formulaic Alphas" (arXiv:1601.00991), not the paper's text. Give this script a plain
text of that appendix - lines of the form ``Alpha#N: <formula>``, a formula may run over several lines - and it
transpiles every formula again and says whether the module still holds exactly that.

    python scripts/research/check_alpha101_port.py --paper-text appendix.txt

Exit code 0 when all 101 formulas are found and every one agrees with the module, 1 otherwise. Reads no market
data and writes nothing.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from sigforge.layer2_factor import alpha101  # noqa: E402
from sigforge.layer2_factor import expression as ex  # noqa: E402
from sigforge.layer2_factor import feature_sets as fsets  # noqa: E402

_HEADING = re.compile(r"Alpha#(\d+)\s*:")
_PAGE_NUMBER = re.compile(r"\n\s*\d{1,3}\s*\n")


def formulas_of(text: str) -> dict[int, str]:
    """Number -> formula, from a text that has ``Alpha#N:`` headings. A formula ends at the next heading, at a
    blank line or at the first line that is not part of an expression."""
    body = _PAGE_NUMBER.sub("\n", text.replace("\f", "\n").replace("−", "-").replace(" ", " "))
    parts = _HEADING.split(body)
    out: dict[int, str] = {}
    for number, chunk in zip(parts[1::2], parts[2::2]):
        lines: list[str] = []
        for line in chunk.strip().splitlines():
            if not line.strip() or re.search(r"[^\sA-Za-z0-9_.,()?:<>=|&^*/+\-]", line) or re.match(r"\s*[A-Z]\.\d", line):
                break
            lines.append(line.strip())
        out[int(number)] = " ".join(lines)
    return out


def compare(formulas: dict[int, str]) -> list[str]:
    """What differs between the formulas of a text and the module; empty when nothing does."""
    stored = dict(alpha101.EXPRESSIONS)
    problems = [f"formula {n} is not in the text" for n in range(1, 102) if n not in formulas]
    for number in sorted(n for n in formulas if 1 <= n <= 101):
        try:
            text = ex.parse(alpha101.transpile(formulas[number]), set_version="v2", limits=fsets.ALPHA101_LIMITS).canonical
        except alpha101.NotPortable as exc:
            if alpha101.NOT_PORTED.get(number) != exc.code:
                problems.append(f"formula {number}: the text needs {exc.code}, the module says "
                                f"{alpha101.NOT_PORTED.get(number) or 'ported'}")
            continue
        except (alpha101.FormulaSyntaxError, ex.ExpressionError) as exc:
            problems.append(f"formula {number} cannot be read: {exc}")
            continue
        if number in alpha101.NOT_PORTED:
            problems.append(f"formula {number} transpiles, but the module lists it as not ported")
        elif stored.get(number) != text:
            problems.append(f"formula {number} differs: the text gives {text!r}, the module holds {stored.get(number)!r}")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--paper-text", required=True, type=Path, help="plain text of the paper's Appendix A")
    args = parser.parse_args(argv)
    formulas = formulas_of(args.paper_text.read_text(encoding="utf-8"))
    problems = compare(formulas)
    print(f"formulas found in the text: {len([n for n in formulas if 1 <= n <= 101])} of 101")
    print(f"ported in the module: {len(alpha101.EXPRESSIONS)}; not ported: {len(alpha101.NOT_PORTED)}; "
          f"ported but never valued: {len(alpha101.NEVER_VALUED)}")
    for line in problems:
        print("DIFFERENT:", line)
    print("the module agrees with the text" if not problems else f"{len(problems)} difference(s)")
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
