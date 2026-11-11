"""The factor expression language: what it accepts, its canonical form and static facts, and evaluation."""
from __future__ import annotations

import math
import random
import statistics

import numpy as np
import pytest

from sigforge.layer2_factor import expression as ex
from sigforge.layer2_factor.expression import ExpressionError, evaluate, parse

# The 11 research panel factors as expressions (design 4.7) and the days before ``ts`` each reads.
PANEL_FACTORS = {
    "ret_1d": ("close / delay(close, 1) - 1", 2),
    "ret_7d": ("close / delay(close, 7) - 1", 8),
    "ret_28d": ("close / delay(close, 28) - 1", 29),
    "vol_28d": ("ts_std(log(close / delay(close, 1)), 28)", 29),
    "size_qv90": ("log(ts_median(quote_volume, 90, 86))", 90),
    "amihud_28d": ("ts_mean(abs(close / delay(close, 1) - 1) / quote_volume, 28)", 29),
    "funding_7d": ("ts_sum(funding, 7)", 7),
    "oi_chg_7d": ("log(oi_value / delay(oi_value, 7))", 8),
    "taker_ratio_7d": ("ts_mean(log(taker_ratio), 7, 6)", 7),
    "long_short_7d": ("ts_mean(log(long_short), 7, 6)", 7),
    "toptrader_ls_7d": ("ts_mean(log(toptrader_ls), 7, 6)", 7),
}


def _code(text: str, **kwargs) -> str:
    with pytest.raises(ExpressionError) as caught:
        parse(text, **kwargs)
    return caught.value.code


def _run(text: str, **fields) -> np.ndarray:
    data = {name: np.asarray(values, dtype=float).reshape(len(values), -1) for name, values in fields.items()}
    return evaluate(parse(text), data)


def _column(text: str, **fields) -> list[float]:
    return _run(text, **fields)[:, 0].tolist()


# --- what the language accepts -------------------------------------------------------------------------------

@pytest.mark.parametrize("text, code", [
    ("", "SYNTAX"),
    ("   ", "SYNTAX"),
    ("close +", "SYNTAX"),
    ("close; close", "SYNTAX"),
    ("close\x00", "SYNTAX"),
    ("close.real", "NOT_ALLOWED"),
    ("close[0]", "NOT_ALLOWED"),
    ("close > 1", "NOT_ALLOWED"),
    ("close if close else 1", "NOT_ALLOWED"),
    ("close ** 2", "NOT_ALLOWED"),
    ("close % 2", "NOT_ALLOWED"),
    ("close // 2", "NOT_ALLOWED"),
    ("+close", "NOT_ALLOWED"),
    ("not close", "NOT_ALLOWED"),
    ("close and close", "NOT_ALLOWED"),
    ("lambda: close", "NOT_ALLOWED"),
    ("[close]", "NOT_ALLOWED"),
    ("(close, close)", "NOT_ALLOWED"),
    ("(x := close)", "NOT_ALLOWED"),
    ("close + 'a'", "NOT_ALLOWED"),
    ("close * True", "NOT_ALLOWED"),
    ("close + None", "NOT_ALLOWED"),
    ("close + 1j", "NOT_ALLOWED"),
    ("close + 1e999", "NOT_ALLOWED"),
    ("close + " + "9" * 150 + "e300", "NOT_ALLOWED"),
    ("close.__class__", "NOT_ALLOWED"),
    ("delay(close, n=1)", "NOT_ALLOWED"),
    ("delay(*close)", "NOT_ALLOWED"),
    ("ex.delay(close, 1)", "NOT_ALLOWED"),
    ("(delay)(close, 1) + log.x", "NOT_ALLOWED"),
    ("open", "UNKNOWN_NAME"),
    ("ret_1d", "UNKNOWN_NAME"),
    ("__import__", "UNKNOWN_NAME"),
    ("eval(close)", "UNKNOWN_NAME"),
    ("delay", "UNKNOWN_NAME"),
    ("close(close)", "UNKNOWN_NAME"),
    ("forward_return", "UNKNOWN_NAME"),
    ("delay(close, 0)", "BAD_ARGUMENT"),
    ("delay(close, -1)", "BAD_ARGUMENT"),
    ("delay(close, 1.0)", "BAD_ARGUMENT"),
    ("delay(close, True)", "BAD_ARGUMENT"),
    ("delay(close, 366)", "BAD_ARGUMENT"),
    ("delay(close, close)", "BAD_ARGUMENT"),
    ("delay(close)", "BAD_ARGUMENT"),
    ("delay(close, 1, 1)", "BAD_ARGUMENT"),
    ("delta(close, 0)", "BAD_ARGUMENT"),
    ("ts_mean(close, 0)", "BAD_ARGUMENT"),
    ("ts_mean(close, -5)", "BAD_ARGUMENT"),
    ("ts_mean(close)", "BAD_ARGUMENT"),
    ("ts_mean(close, 7, 0)", "BAD_ARGUMENT"),
    ("ts_mean(close, 7, 8)", "BAD_ARGUMENT"),
    ("ts_mean(close, 7, 6, 5)", "BAD_ARGUMENT"),
    ("log()", "BAD_ARGUMENT"),
    ("log(close, 2)", "BAD_ARGUMENT"),
    ("cs_rank(close, 5)", "BAD_ARGUMENT"),
    ("1 + 2", "NO_FIELD"),
    ("log(3)", "NO_FIELD"),
])
def test_rejects_what_is_not_part_of_the_language(text, code):
    assert _code(text) == code


def test_limits_on_length_nodes_and_nesting():
    assert _code("close + " * 30 + "close") == "TOO_LONG"
    assert _code("+".join(["close"] * 16)) == "TOO_COMPLEX"  # 16 fields and 15 additions: 31 nodes
    assert parse("+".join(["close"] * 15)).nodes == 29
    assert _code("log(abs(log(abs(log(abs(log(close)))))))") == "TOO_COMPLEX"  # 7 nested calls
    assert parse("log(abs(log(abs(log(abs(close))))))").nodes == 7


def test_unknown_operator_set():
    assert _code("close", set_version="v999") == "UNKNOWN_SET"
    assert _code("close", set_version="../v1") == "UNKNOWN_SET"
    assert _code("close", set_version="os") == "UNKNOWN_SET"


def test_the_operator_set_is_the_whole_vocabulary():
    ops = ex.load_operator_set("v1")
    assert sorted(ops.fields) == ["close", "funding", "long_short", "oi_value", "oi_value_mean", "quote_volume",
                                  "taker_ratio", "toptrader_ls"]
    assert sorted(ops.functions) == ["abs", "cs_rank", "cs_zscore", "delay", "delta", "log", "sign", "ts_max",
                                     "ts_mean", "ts_median", "ts_min", "ts_rank", "ts_std", "ts_sum"]
    assert {f.kind for f in ops.functions.values()} == set(ex.KINDS)
    assert {f.family for f in ops.fields.values()} == set(ex.FAMILY_ORDER)
    assert ex.set_relpath("v1") == "src/sigforge/layer2_factor/expression_sets/v1.py"


# --- canonical form and static facts ---------------------------------------------------------------------------

def test_canonical_form_ignores_spacing_and_redundant_brackets():
    a = parse("close/delay( close,28 )-1")
    b = parse("(close / delay(close, 28)) - 1")
    c = parse("  ((close / delay(close, 28)) - 1.0)  ")
    assert a.canonical == b.canonical == c.canonical == "(close / delay(close, 28)) - 1"
    assert a.sha256 == b.sha256 == c.sha256
    assert parse("close / (delay(close, 28) - 1)").sha256 != a.sha256
    assert parse("-close").canonical == "-close"
    assert parse("close * -1").canonical == "close * -1"
    assert parse("ts_mean(log(taker_ratio), 7, 6)").canonical == "ts_mean(log(taker_ratio), 7, 6)"
    assert parse("log((oi_value/delay(oi_value,28)))").canonical == "log(oi_value / delay(oi_value, 28))"  # no doubled brackets
    assert parse("ts_std(log(close / delay(close, 1)), 28)").canonical == "ts_std(log(close / delay(close, 1)), 28)"
    assert parse("abs(-(close - 1)) * 2").canonical == "abs(-(close - 1)) * 2"
    assert parse("cs_rank(-close) - (-close)").canonical == "cs_rank(-close) - (-close)"


@pytest.mark.parametrize("text", [text for text, _ in PANEL_FACTORS.values()] + [
    "-(close + quote_volume) / 0.5", "cs_rank(-delta(log(close), 5)) * ts_rank(quote_volume, 20, 10)", "-(-close)"])
def test_canonical_form_is_stable(text):
    parsed = parse(text)
    again = parse(parsed.canonical)
    assert (again.canonical, again.sha256, again.lookback_days) == (parsed.canonical, parsed.sha256, parsed.lookback_days)


def test_hash_covers_the_operator_set_version(monkeypatch):
    v1 = ex.load_operator_set("v1")
    real = ex.load_operator_set
    monkeypatch.setattr(ex, "load_operator_set", lambda version: v1 if version == "v2" else real(version))
    assert parse("close", set_version="v2").canonical == parse("close").canonical
    assert parse("close", set_version="v2").sha256 != parse("close").sha256


@pytest.mark.parametrize("factor_id", sorted(PANEL_FACTORS))
def test_lookback_days_of_the_panel_factors(factor_id):
    text, days = PANEL_FACTORS[factor_id]
    assert parse(text).lookback_days == days


def test_lookback_adds_along_nesting_and_takes_the_longest_branch():
    assert parse("close").lookback_days == 1
    assert parse("delta(close, 5)").lookback_days == 6
    assert parse("ts_mean(delay(close, 3), 10)").lookback_days == 13
    assert parse("ts_mean(close, 10) / ts_mean(quote_volume, 60)").lookback_days == 60
    assert parse("cs_rank(ts_std(close, 20))").lookback_days == 20


def test_fields_and_families():
    parsed = parse("ts_sum(funding, 7) * log(oi_value / close) + funding")
    assert parsed.fields == ("funding", "oi_value", "close")
    assert parsed.families == ("price", "funding", "derivative_metrics")
    assert ex.derive_family(parsed.families) == "derivative_metrics"
    assert ex.derive_family(parse("funding / close").families) == "funding"
    assert ex.derive_family(parse("close").families) == "price"
    with pytest.raises(ExpressionError):
        ex.derive_family(["price", "onchain"])
    with pytest.raises(ExpressionError):
        ex.derive_family([])


# --- evaluation ------------------------------------------------------------------------------------------------

NAN = float("nan")


def _same(got, want):
    assert len(got) == len(want)
    for g, w in zip(got, want):
        assert (math.isnan(g) and math.isnan(w)) or g == pytest.approx(w, rel=1e-12, abs=1e-15), (got, want)


def test_arithmetic_and_missing_values():
    _same(_column("close * 2 - 1", close=[1, NAN, 3]), [1, NAN, 5])
    _same(_column("close / quote_volume", close=[1, 2, 3], quote_volume=[2, 0, NAN]), [0.5, NAN, NAN])
    _same(_column("close / (close - close)", close=[1, 2]), [NAN, NAN])
    _same(_column("close * (1 / 0)", close=[1, 2]), [NAN, NAN])
    _same(_column("log(close)", close=[math.e, 0, -1, NAN]), [1, NAN, NAN, NAN])
    _same(_column("abs(-close) + sign(close)", close=[-2, 0, 3]), [1, 0, 4])


def test_delay_and_delta_only_look_back():
    _same(_column("delay(close, 2)", close=[1, 2, 3, 4]), [NAN, NAN, 1, 2])
    _same(_column("delta(close, 1)", close=[1, 3, 6, NAN, 10]), [NAN, 2, 3, NAN, NAN])


def test_a_window_needs_every_day_unless_min_obs_says_otherwise():
    close = [1, 2, NAN, 4, 5, 6]
    _same(_column("ts_sum(close, 3)", close=close), [NAN, NAN, NAN, NAN, NAN, 15])
    _same(_column("ts_sum(close, 3, 2)", close=close), [NAN, 3, 3, 6, 9, 15])
    _same(_column("ts_mean(close, 3, 2)", close=close), [NAN, 1.5, 1.5, 3, 4.5, 5])
    _same(_column("ts_min(close, 3, 1)", close=close), [1, 1, 1, 2, 4, 4])
    _same(_column("ts_max(close, 3, 1)", close=close), [1, 2, 2, 4, 5, 6])
    _same(_column("ts_median(close, 3, 2)", close=close), [NAN, 1.5, 1.5, 3, 4.5, 5])
    _same(_column("ts_median(close, 4, 3)", close=[5, 1, 9, 3, NAN]), [NAN, NAN, 5, 4, 3])
    _same(_column("ts_mean(close, 1)", close=close), close)


def test_window_statistics_match_the_standard_library():
    rng = random.Random(7)
    close = [rng.uniform(1, 100) for _ in range(40)]
    for n in (2, 5, 28):
        std, med = _column(f"ts_std(close, {n})", close=close), _column(f"ts_median(close, {n})", close=close)
        for i in range(len(close)):
            window = close[i - n + 1:i + 1] if i >= n - 1 else None
            _same([std[i]], [statistics.stdev(window) if window else NAN])
            _same([med[i]], [statistics.median(window) if window else NAN])


def test_std_of_a_constant_window_is_exactly_zero():
    close = [0.1] * 30 + [0.3]
    std = _column("ts_std(close, 28)", close=close)
    assert std[27:30] == [0.0, 0.0, 0.0] and std[30] > 0
    assert _column("ts_std(log(close / delay(close, 1)), 28)", close=close)[28:30] == [0.0, 0.0]
    _same(_column("ts_std(close, 3, 1)", close=[5, NAN, NAN, NAN]), [NAN, NAN, NAN, NAN])  # one value: no deviation


def test_ts_rank_is_the_standing_of_the_current_value():
    _same(_column("ts_rank(close, 4)", close=[1, 2, 3, 4, 0, 4]), [NAN, NAN, NAN, 1, 0.25, 0.875])
    _same(_column("ts_rank(close, 3, 2)", close=[2, 2, NAN, 5]), [NAN, 0.75, NAN, 1])


def test_cross_section_ranks_inside_the_universe_only():
    close = np.array([[3.0, 1.0, 3.0, np.nan, 9.0]])
    np.testing.assert_allclose(evaluate(parse("cs_rank(close)"), {"close": close}),
                               [[0.625, 0.25, 0.625, np.nan, 1.0]], equal_nan=True)
    universe = np.array([[True, True, True, True, False]])
    np.testing.assert_allclose(evaluate(parse("cs_rank(close)"), {"close": close}, universe=universe),
                               [[2.5 / 3, 1 / 3, 2.5 / 3, np.nan, np.nan]], equal_nan=True)
    z = evaluate(parse("cs_zscore(close)"), {"close": np.array([[1.0, 2.0, 3.0, np.nan], [4.0, 4.0, 4.0, 4.0]])})
    np.testing.assert_allclose(z, [[-1, 0, 1, np.nan], [np.nan] * 4], equal_nan=True)
    assert np.isnan(evaluate(parse("cs_zscore(close)"), {"close": close}, universe=universe)[0, 4])


def test_evaluate_checks_shapes():
    parsed = parse("close / quote_volume")
    with pytest.raises(ValueError, match="one shape"):
        evaluate(parsed, {"close": np.ones((3, 2)), "quote_volume": np.ones((4, 2))})
    with pytest.raises(ValueError, match="universe"):
        evaluate(parsed, {"close": np.ones((3, 2)), "quote_volume": np.ones((3, 2))}, universe=np.ones((3, 1), bool))
    with pytest.raises(KeyError):
        evaluate(parsed, {"close": np.ones((3, 2))})


# --- point in time: the past of a result never depends on what comes later ---------------------------------------

def _random_expression(rng: random.Random, depth: int = 0) -> str:
    fields = ("close", "quote_volume", "funding")
    if depth >= 3 or rng.random() < 0.25:
        return rng.choice(fields)
    kind = rng.choice(("bin", "bin", "neg", "elementwise", "lag", "window", "cross"))
    inner = _random_expression(rng, depth + 1)
    if kind == "bin":
        return f"({inner} {rng.choice('+-*/')} {rng.choice((_random_expression(rng, depth + 1), '2', '0.5'))})"
    if kind == "neg":
        return f"(-{inner})"
    if kind == "elementwise":
        return f"{rng.choice(('log', 'abs', 'sign'))}({inner})"
    if kind == "lag":
        return f"{rng.choice(('delay', 'delta'))}({inner}, {rng.randint(1, 6)})"
    if kind == "cross":
        return f"{rng.choice(('cs_rank', 'cs_zscore'))}({inner})"
    n = rng.randint(1, 8)
    name = rng.choice(("ts_sum", "ts_mean", "ts_std", "ts_median", "ts_min", "ts_max", "ts_rank"))
    return f"{name}({inner}, {n}, {rng.randint(1, n)})" if rng.random() < 0.5 else f"{name}({inner}, {n})"


def test_truncating_the_future_or_the_far_past_never_changes_a_value():
    rng = random.Random(20261111)
    gen = np.random.default_rng(20261111)
    days, symbols = 60, 7
    data = {name: np.exp(gen.normal(size=(days, symbols))) for name in ("close", "quote_volume", "funding")}
    for matrix in data.values():
        matrix[gen.random(matrix.shape) < 0.05] = np.nan
    universe = gen.random((days, symbols)) < 0.85
    checked = 0
    while checked < 60:
        text = _random_expression(rng)
        try:
            parsed = parse(text)
        except ExpressionError as exc:
            assert exc.code in ("TOO_COMPLEX", "TOO_LONG", "NO_FIELD"), text
            continue
        checked += 1
        full = evaluate(parsed, data, universe=universe)
        assert np.isfinite(full[np.isfinite(full)]).all()
        cut = rng.randint(parsed.lookback_days, days - 1)  # drop every row after ``cut``
        head = evaluate(parsed, {k: v[:cut + 1] for k, v in data.items()}, universe=universe[:cut + 1])
        np.testing.assert_array_equal(head, full[:cut + 1], err_msg=text)
        # the last row reads ``lookback_days`` rows: the result at ``cut`` is the same from that tail alone
        first = cut + 1 - parsed.lookback_days
        tail = evaluate(parsed, {k: v[first:cut + 1] for k, v in data.items()}, universe=universe[first:cut + 1])
        np.testing.assert_array_equal(tail[-1], full[cut], err_msg=text)
