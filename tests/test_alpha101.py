"""The formulaic alphas of Kakushadze (2016) as v2 expressions (CHG-2026-11-073): the transpiler from the
paper's notation, what was and was not ported, and every expression of the formula feature sets computed twice -
by the engine and by the tests' own evaluator."""
from __future__ import annotations

import numpy as np
import pytest

from sigforge.layer2_factor import alpha101
from sigforge.layer2_factor import expression as ex
from sigforge.layer2_factor import feature_sets as fsets
from tests import expression_reference as reference

RNG = np.random.default_rng(101)
DAYS, SYMBOLS = 300, 10
CLOSE = 50 * np.exp(np.cumsum(RNG.normal(0, 0.03, (DAYS, SYMBOLS)), axis=0))
OPEN = np.vstack([CLOSE[:1], CLOSE[:-1]]) * np.exp(RNG.normal(0, 0.004, (DAYS, SYMBOLS)))
HIGH = np.maximum(OPEN, CLOSE) * np.exp(np.abs(RNG.normal(0, 0.01, (DAYS, SYMBOLS))))
LOW = np.minimum(OPEN, CLOSE) * np.exp(-np.abs(RNG.normal(0, 0.01, (DAYS, SYMBOLS))))
VOLUME = np.exp(RNG.normal(12, 0.6, (DAYS, SYMBOLS)))
DATA = {"open": OPEN, "high": HIGH, "low": LOW, "close": CLOSE, "volume": VOLUME, "vwap": (HIGH + LOW + CLOSE) / 3}
UNIVERSE = np.ones((DAYS, SYMBOLS), dtype=bool)
UNIVERSE[:, -1] = False  # never a member
UNIVERSE[40:70, 3] = False  # out for a month


def canonical(formula: str) -> str:
    return ex.parse(alpha101.transpile(formula), set_version="v2", limits=fsets.ALPHA101_LIMITS).canonical


# --- the transpiler ----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("formula, expected", [
    ("rank(close)", "cs_rank(close)"),
    ("returns", "(close / delay(close, 1)) - 1"),
    ("adv20", "ts_mean(volume, 20)"),
    ("(-1 * correlation(open, volume, 10))", "-1 * ts_corr(open, volume, 10)"),
    ("delta(close, 3.9)", "delta(close, 3)"),  # a non-integer number of days is floored
    ("Ts_Rank(close, 7.45404)", "ts_rank(close, 7)"),  # names are case insensitive
    ("stddev(returns, 20) / sum(close, 5)", "ts_std((close / delay(close, 1)) - 1, 20) / ts_sum(close, 5)"),
    ("min(low, 5)", "ts_min(low, 5)"),  # the paper: min(x, d) = ts_min(x, d)
    ("max(rank(close), rank(open))", "emax(cs_rank(close), cs_rank(open))"),  # two series: the larger of the two
    ("scale(close)", "cs_scale(close)"),
    ("scale(close, 2)", "cs_scale(close) * 2"),
    ("(high * low)^0.5 - vwap", "power(high * low, 0.5) - vwap"),
    ("-close^2", "-power(close, 2)"),
    ("SignedPower(close, 2.)", "signed_power(close, 2)"),
    ("(close < open) ? high : low", "where(lt(close, open), high, low)"),
    ("((1 < close) || (close == 1)) ? 1 : (-1 * 1)", "where(emax(lt(1, close), eq(close, 1)), 1, -1 * 1)"),
    ("(close > open) && (open >= low)", "emin(gt(close, open), ge(open, low))"),
    ("close != open", "1 - eq(close, open)"),
    ("(0 < low) ? close : ((high < 0) ? open : vwap)", "where(lt(0, low), close, where(lt(high, 0), open, vwap))"),
    ("decay_linear(close, 4.2) + product(close, 2) + covariance(high, low, 3) + ts_argmax(close, 5)",
     "((ts_decay_linear(close, 4) + ts_product(close, 2)) + ts_cov(high, low, 3)) + ts_argmax(close, 5)"),
    ("((close - open) / ((high - low) + .001))", "(close - open) / ((high - low) + 0.001)"),
])
def test_a_formula_in_the_papers_notation_becomes_a_v2_expression(formula, expected):
    assert canonical(formula) == expected


@pytest.mark.parametrize("formula, code", [
    ("indneutralize(close, IndClass.sector)", alpha101.NOT_PORTABLE_INDUSTRY),
    ("rank(IndNeutralize(vwap, IndClass.subindustry)) * 2", alpha101.NOT_PORTABLE_INDUSTRY),
    ("rank(returns * cap)", alpha101.NOT_PORTABLE_MARKET_CAP),
])
def test_a_formula_that_needs_industries_or_market_cap_is_not_portable(formula, code):
    with pytest.raises(alpha101.NotPortable) as refused:
        alpha101.transpile(formula)
    assert refused.value.code == code and code in alpha101.REASONS


@pytest.mark.parametrize("formula", ["", "rank(", "rank(close))", "close $ open", "foo(close)", "rank(close, open)",
                                     "delay(close, open)", "delay(close, 0.5)", "sector", "close ? open"])
def test_text_that_is_not_a_formula_is_refused(formula):
    with pytest.raises(alpha101.FormulaSyntaxError):
        alpha101.transpile(formula)


# --- what the module holds -----------------------------------------------------------------------------------------

def test_the_ported_and_the_left_out_formulas_are_the_hundred_and_one():
    ported = [number for number, _ in alpha101.EXPRESSIONS]
    assert ported == sorted(ported) and len(ported) == 82 and len(alpha101.NOT_PORTED) == 19
    assert sorted([*ported, *alpha101.NOT_PORTED]) == list(range(1, 102))
    assert [n for n, code in alpha101.NOT_PORTED.items() if code == alpha101.NOT_PORTABLE_MARKET_CAP] == [56]
    assert set(alpha101.NOT_PORTED.values()) == {alpha101.NOT_PORTABLE_INDUSTRY, alpha101.NOT_PORTABLE_MARKET_CAP}
    assert set(alpha101.NEVER_VALUED) <= set(ported)


def test_every_stored_expression_is_canonical_and_within_the_sets_limits():
    limits = fsets.ALPHA101_LIMITS
    longest = nodes = 0
    for number, text in alpha101.EXPRESSIONS:
        parsed = ex.parse(text, set_version="v2", limits=limits)
        assert parsed.canonical == text, number
        assert set(parsed.fields) <= {"open", "high", "low", "close", "volume", "vwap"}, number
        assert parsed.families == ("price",) and parsed.lookback_days <= 260, number
        longest, nodes = max(longest, len(text)), max(nodes, parsed.nodes)
    assert (longest, nodes) == (304, 52)
    too_long = [n for n, text in alpha101.EXPRESSIONS if _refused_by_the_form(text)]
    assert 101 not in too_long and len(too_long) == 13


def _refused_by_the_form(text: str) -> bool:
    try:
        ex.parse(text, set_version="v2")
    except ex.ExpressionError as exc:
        assert exc.code in ("TOO_LONG", "TOO_COMPLEX")
        return True
    return False


def test_the_feature_set_holds_the_ported_formulas_that_have_a_value():
    fs = fsets.FEATURE_SETS["alpha101_v1"]
    kept = [n for n, _ in alpha101.EXPRESSIONS if n not in alpha101.NEVER_VALUED]
    assert [fid for fid, _ in fs.features] == [f"A{n:03d}" for n in kept] and len(kept) == 81
    assert fs.ids[0] == "alpha101_v1:A001" and fs.ids[-1] == "alpha101_v1:A101" and "alpha101_v1:A096" not in fs.ids
    assert fs.set_version == "v2" and fs.limits == fsets.ALPHA101_LIMITS and fs.lookback_days == 251
    assert set(fs.fields) == {"open", "high", "low", "close", "volume", "vwap"}
    described = fsets.describe(fs)
    assert described["features"] == 81 and described["sha256"] == fsets.feature_set_sha256(fs)
    assert described["sha256"].startswith("c2721cfd5e84")


# --- the engine against the tests' own evaluator -------------------------------------------------------------------

def _both_ways(text: str):
    parsed = ex.parse(text, set_version="v2", limits=fsets.ALPHA101_LIMITS)
    inputs = {name: DATA[name] for name in parsed.fields}
    return (ex.evaluate(parsed, inputs, universe=UNIVERSE), reference.evaluate(parsed.tree, inputs, universe=UNIVERSE))


@pytest.mark.parametrize("number, text", alpha101.EXPRESSIONS, ids=[f"A{n:03d}" for n, _ in alpha101.EXPRESSIONS])
def test_an_alpha_computed_by_the_engine_equals_the_reference(number, text):
    got, want = _both_ways(text)
    assert np.array_equal(np.isfinite(got), np.isfinite(want))  # missing in the same places
    ok = np.isfinite(want)
    assert np.allclose(got[ok], want[ok], rtol=1e-8, atol=1e-10)
    assert not np.isfinite(got[:, -1]).any() or "cs_" not in text  # a cross-section never reaches a non-member


def test_every_alpha158_feature_computed_by_the_engine_equals_the_reference():
    for fid, text in fsets.FEATURE_SETS["alpha158_v1"].features:
        got, want = _both_ways(text)
        assert np.array_equal(np.isfinite(got), np.isfinite(want)), fid
        ok = np.isfinite(want)
        assert np.allclose(got[ok], want[ok], rtol=1e-8, atol=1e-10), fid


def test_most_alphas_have_values_on_ordinary_bars():
    last = slice(DAYS - 30, DAYS)
    empty = [n for n, text in alpha101.EXPRESSIONS if not np.isfinite(_both_ways(text)[0][last, :-1]).any()]
    assert set(empty) <= set(alpha101.NEVER_VALUED)


# --- the check against a text of the appendix ------------------------------------------------------------------------

def _check_script():
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "scripts" / "research" / "check_alpha101_port.py"
    spec = importlib.util.spec_from_file_location("check_alpha101_port", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_check_reads_formulas_from_a_text_and_compares_them_with_the_module(tmp_path, capsys):
    check = _check_script()
    text = ("some heading\nAlpha#100\n: indneutralize(close,\n IndClass.sector)\n\n17\n\f\n"
            "Alpha#101:\n ((close - open) / ((high -\nlow) + .001)) \nA.1. Functions and Operators\nrank(x) = something\n")
    formulas = check.formulas_of(text)
    assert formulas == {100: "indneutralize(close, IndClass.sector)", 101: "((close - open) / ((high - low) + .001))"}
    problems = check.compare(formulas)
    assert len(problems) == 99 and all("is not in the text" in line for line in problems)  # the two given agree
    wrong = check.compare({**formulas, 101: "((close - open) / ((high - low) + .002))", 100: "rank(close)"})
    assert sum("formula 101 differs" in line for line in wrong) == 1
    assert sum("formula 100 transpiles, but the module lists it as not ported" in line for line in wrong) == 1
    assert any("formula 1 needs" not in line for line in wrong)
    moved = check.compare({**formulas, 1: "rank(returns * cap)"})
    assert any(line.startswith("formula 1: the text needs MARKET_CAP") for line in moved)
    path = tmp_path / "appendix.txt"
    path.write_text(text, encoding="utf-8")
    assert check.main(["--paper-text", str(path)]) == 1
    assert "formulas found in the text: 2 of 101" in capsys.readouterr().out
