"""The formulaic alphas of Kakushadze (2016), "101 Formulaic Alphas" (arXiv:1601.00991), as expressions of
operator set ``v2`` (owner 2026-11-12, CHG-2026-11-073). Research only.

``transpile`` turns a formula written in the paper's notation into a ``v2`` expression, mechanically; the
expressions below were produced by it from the paper's Appendix A and are kept here in this repository's own
language (the paper's text is not copied; ``scripts/research/check_alpha101_port.py`` re-derives every
expression from a text of the appendix and compares). The paper says its formulas are published with the
permission of WorldQuant LLC, which keeps the rights to them: this is an implementation for the owner's own
research.

How the paper's notation maps (its Appendix A.1 and A.2):

==========================  =========================================================================
paper                       here
==========================  =========================================================================
``returns``                 ``close / delay(close, 1) - 1``
``open high low close``     the same fields; ``volume`` is the base-asset volume, ``vwap`` quote volume / volume
``adv{d}``                  ``ts_mean(volume, d)``: the average daily volume, in the units of ``volume`` (see below)
``rank(x)``                 ``cs_rank(x)`` (0 < rank <= 1 among the day's universe)
``scale(x)``                ``cs_scale(x)``
``delay delta``             the same, with the days floored
``correlation covariance``  ``ts_corr`` ``ts_cov``
``sum product stddev``      ``ts_sum`` ``ts_product`` ``ts_std``
``decay_linear``            ``ts_decay_linear``
``ts_min ts_max ts_rank``   the same; ``ts_argmax`` / ``ts_argmin`` count from 1 (the oldest day) to d (today)
``min(x, d) max(x, d)``     ``ts_min`` / ``ts_max`` when ``d`` is a number (the paper's definition); the smaller /
                            larger of two series (``emin`` / ``emax``) when both arguments are series
``signedpower(x, a)``       ``signed_power(x, a)``; in the two formulas that use it the base is never negative
``x ^ a``                   ``power(x, a)``
``a < b`` ... ``a == b``    ``lt`` ``gt`` ``le`` ``ge`` ``eq``: 1 or 0, missing when a side is missing
``a || b``, ``a && b``      ``emax(a, b)``, ``emin(a, b)`` of the 1 / 0 values
``c ? x : y``               ``where(c, x, y)``
a non-integer number of     floored, as the paper says
days
==========================  =========================================================================

**``adv{d}``.** The paper's A.2 calls it the average daily *dollar* volume, but its formulas compare it with
``volume`` and divide ``volume`` by it (``adv20 < volume``, ``volume / adv20``) and multiply it by ``vwap`` to
get dollars, so it is taken in the units of ``volume`` here; a dollar ``adv`` would turn those comparisons into
"is the price below 1".

**Not ported** (``NOT_PORTED``): the formulas that neutralize by industry (``IndNeutralize`` with an industry
classification: perpetual contracts have none) and the one that uses the market capitalization.
**Ported but never valued** (``NEVER_VALUED``): see the note at the end of this module.

Differences a reader should know: a window needs every day (the paper does not say); a division by zero and a
comparison with a missing side are missing; cross-sectional functions see the month's universe members only, so
a formula that ranks inside a long window has no value until a contract has been a member that long.
"""
from __future__ import annotations

import math
import re

NOT_PORTABLE_INDUSTRY = "INDUSTRY"
NOT_PORTABLE_MARKET_CAP = "MARKET_CAP"
REASONS = {
    NOT_PORTABLE_INDUSTRY: "neutralizes by an industry classification, which perpetual contracts do not have",
    NOT_PORTABLE_MARKET_CAP: "uses the market capitalization, which the research stores do not hold",
}


class NotPortable(ValueError):
    """A formula that needs an input the research data does not have; ``code`` is one of ``REASONS``."""

    def __init__(self, code: str) -> None:
        super().__init__(f"{code}: {REASONS[code]}")
        self.code = code


class FormulaSyntaxError(ValueError):
    """Text that is not a formula in the paper's notation."""


_TOKEN = re.compile(r"\s*(?:(\d+\.\d*|\.\d+|\d+)|([A-Za-z_][A-Za-z_0-9]*(?:\.[A-Za-z_][A-Za-z_0-9]*)?)|"
                    r"(\|\||&&|<=|>=|==|!=|[-+*/^<>?:(),]))")
_FIELDS = ("open", "high", "low", "close", "volume", "vwap")
_RETURNS = "(close / delay(close, 1) - 1)"
_COMPARE = {"<": "lt", ">": "gt", "<=": "le", ">=": "ge", "==": "eq"}
_WINDOW = {"correlation": ("ts_corr", 2), "covariance": ("ts_cov", 2), "decay_linear": ("ts_decay_linear", 1),
           "ts_min": ("ts_min", 1), "ts_max": ("ts_max", 1), "ts_argmax": ("ts_argmax", 1),
           "ts_argmin": ("ts_argmin", 1), "ts_rank": ("ts_rank", 1), "sum": ("ts_sum", 1),
           "product": ("ts_product", 1), "stddev": ("ts_std", 1)}
_LAG = ("delay", "delta")
_PLAIN = {"rank": "cs_rank", "log": "log", "abs": "abs", "sign": "sign"}


def _tokens(formula: str) -> list[tuple[str, str]]:
    out, at = [], 0
    text = formula.strip()
    while at < len(text):
        m = _TOKEN.match(text, at)
        if not m or m.end() == at:
            raise FormulaSyntaxError(f"cannot read the formula at {text[at:at + 20]!r}")
        if m.group(1):
            out.append(("num", m.group(1)))
        elif m.group(2):
            out.append(("name", m.group(2)))
        else:
            out.append(("op", m.group(3)))
        at = m.end()
        while at < len(text) and text[at].isspace():
            at += 1
    return out


class _Parser:
    """Recursive descent over the paper's notation; every node is ``(kind, ...)``."""

    def __init__(self, tokens: list[tuple[str, str]]) -> None:
        self.tokens, self.at = tokens, 0

    def peek(self) -> tuple[str, str] | None:
        return self.tokens[self.at] if self.at < len(self.tokens) else None

    def take(self, value: str | None = None) -> tuple[str, str]:
        token = self.peek()
        if token is None or (value is not None and token != ("op", value)):
            raise FormulaSyntaxError(f"expected {value or 'more'} at token {self.at}")
        self.at += 1
        return token

    def op(self, *values: str) -> str | None:
        token = self.peek()
        if token and token[0] == "op" and token[1] in values:
            self.at += 1
            return token[1]
        return None

    def ternary(self) -> tuple:
        cond = self.either()
        if self.op("?"):
            yes = self.ternary()
            self.take(":")
            return ("if", cond, yes, self.ternary())
        return cond

    def either(self) -> tuple:
        node = self.both()
        while self.op("||"):
            node = ("or", node, self.both())
        return node

    def both(self) -> tuple:
        node = self.compare()
        while self.op("&&"):
            node = ("and", node, self.compare())
        return node

    def compare(self) -> tuple:
        node = self.add()
        sign = self.op("<", ">", "<=", ">=", "==", "!=")
        return ("cmp", sign, node, self.add()) if sign else node

    def add(self) -> tuple:
        node = self.mul()
        while (sign := self.op("+", "-")):
            node = ("bin", sign, node, self.mul())
        return node

    def mul(self) -> tuple:
        node = self.unary()
        while (sign := self.op("*", "/")):
            node = ("bin", sign, node, self.unary())
        return node

    def unary(self) -> tuple:
        if self.op("-"):
            return ("neg", self.unary())
        return self.power()

    def power(self) -> tuple:
        base = self.atom()
        return ("pow", base, self.unary()) if self.op("^") else base

    def atom(self) -> tuple:
        kind, value = self.take()
        if kind == "num":
            return ("num", value)
        if kind == "name":
            if self.op("("):
                args = [self.ternary()]
                while self.op(","):
                    args.append(self.ternary())
                self.take(")")
                return ("call", value.lower(), args)
            return ("name", value)
        if (kind, value) == ("op", "("):
            node = self.ternary()
            self.take(")")
            return node
        raise FormulaSyntaxError(f"unexpected {value!r} at token {self.at - 1}")


def _days(node: tuple, what: str) -> int:
    """A window or a lag: a number literal, floored (the paper's rule for a non-integer number of days)."""
    if node[0] != "num":
        raise FormulaSyntaxError(f"the days of {what} must be a number")
    days = math.floor(float(node[1]))
    if days < 1:
        raise FormulaSyntaxError(f"the days of {what} must be at least 1")
    return days


def _number(text: str) -> str:
    value = float(text)
    return str(int(value)) if value.is_integer() else repr(value)


def _emit(node: tuple) -> str:
    kind = node[0]
    if kind == "num":
        return _number(node[1])
    if kind == "name":
        name = node[1].lower()
        if name in _FIELDS:
            return name
        if name == "returns":
            return _RETURNS
        if re.fullmatch(r"adv\d+", name):
            return f"ts_mean(volume, {int(name[3:])})"
        if name == "cap":
            raise NotPortable(NOT_PORTABLE_MARKET_CAP)
        if name.startswith("indclass"):
            raise NotPortable(NOT_PORTABLE_INDUSTRY)
        raise FormulaSyntaxError(f"unknown input {node[1]!r}")
    if kind == "neg":
        return f"(-{_emit(node[1])})"
    if kind == "bin":
        return f"({_emit(node[2])} {node[1]} {_emit(node[3])})"
    if kind == "pow":
        return f"power({_emit(node[1])}, {_emit(node[2])})"
    if kind == "cmp":
        if node[1] == "!=":
            return f"(1 - eq({_emit(node[2])}, {_emit(node[3])}))"
        return f"{_COMPARE[node[1]]}({_emit(node[2])}, {_emit(node[3])})"
    if kind == "or":
        return f"emax({_emit(node[1])}, {_emit(node[2])})"
    if kind == "and":
        return f"emin({_emit(node[1])}, {_emit(node[2])})"
    if kind == "if":
        return f"where({_emit(node[1])}, {_emit(node[2])}, {_emit(node[3])})"
    name, args = node[1], node[2]
    if name == "indneutralize":
        raise NotPortable(NOT_PORTABLE_INDUSTRY)
    if name in _PLAIN and len(args) == 1:
        return f"{_PLAIN[name]}({_emit(args[0])})"
    if name == "scale" and len(args) in (1, 2):
        scaled = f"cs_scale({_emit(args[0])})"
        return scaled if len(args) == 1 else f"({scaled} * {_emit(args[1])})"
    if name == "signedpower" and len(args) == 2:
        return f"signed_power({_emit(args[0])}, {_emit(args[1])})"
    if name in _LAG and len(args) == 2:
        return f"{name}({_emit(args[0])}, {_days(args[1], name)})"
    if name in ("min", "max") and len(args) == 2:
        if args[1][0] == "num":  # the paper: min(x, d) = ts_min(x, d)
            return f"ts_{name}({_emit(args[0])}, {_days(args[1], name)})"
        return f"e{name}({_emit(args[0])}, {_emit(args[1])})"
    if name in _WINDOW and len(args) == _WINDOW[name][1] + 1:
        target, series = _WINDOW[name]
        inner = ", ".join(_emit(a) for a in args[:series])
        return f"{target}({inner}, {_days(args[series], name)})"
    raise FormulaSyntaxError(f"unknown function or wrong number of arguments: {name}({len(args)})")


def transpile(formula: str) -> str:
    """The ``v2`` expression of a formula in the paper's notation (not yet in canonical form).

    ``NotPortable`` for a formula that needs an industry classification or the market capitalization;
    ``FormulaSyntaxError`` for text that is not a formula."""
    parser = _Parser(_tokens(formula))
    tree = parser.ternary()
    if parser.peek() is not None:
        raise FormulaSyntaxError(f"text left after the formula at token {parser.at}")
    return _emit(tree)


# --- the ported formulas -------------------------------------------------------------------------------------
# (number, canonical v2 expression), produced by ``transpile`` from the paper's Appendix A; do not edit by hand.
# BEGIN EXPRESSIONS
EXPRESSIONS: tuple[tuple[int, str], ...] = (
    (1, "cs_rank(ts_argmax(signed_power(where(lt((close / delay(close, 1)) - 1, 0), ts_std((close / delay(close, 1)) - 1, 20), close), 2), 5)) - 0.5"),
    (2, "-1 * ts_corr(cs_rank(delta(log(volume), 2)), cs_rank((close - open) / open), 6)"),
    (3, "-1 * ts_corr(cs_rank(open), cs_rank(volume), 10)"),
    (4, "-1 * ts_rank(cs_rank(low), 9)"),
    (5, "cs_rank(open - (ts_sum(vwap, 10) / 10)) * (-1 * abs(cs_rank(close - vwap)))"),
    (6, "-1 * ts_corr(open, volume, 10)"),
    (7, "where(lt(ts_mean(volume, 20), volume), (-1 * ts_rank(abs(delta(close, 7)), 60)) * sign(delta(close, 7)), -1 * 1)"),
    (8, "-1 * cs_rank((ts_sum(open, 5) * ts_sum((close / delay(close, 1)) - 1, 5)) - delay(ts_sum(open, 5) * ts_sum((close / delay(close, 1)) - 1, 5), 10))"),
    (9, "where(lt(0, ts_min(delta(close, 1), 5)), delta(close, 1), where(lt(ts_max(delta(close, 1), 5), 0), delta(close, 1), -1 * delta(close, 1)))"),
    (10, "cs_rank(where(lt(0, ts_min(delta(close, 1), 4)), delta(close, 1), where(lt(ts_max(delta(close, 1), 4), 0), delta(close, 1), -1 * delta(close, 1))))"),
    (11, "(cs_rank(ts_max(vwap - close, 3)) + cs_rank(ts_min(vwap - close, 3))) * cs_rank(delta(volume, 3))"),
    (12, "sign(delta(volume, 1)) * (-1 * delta(close, 1))"),
    (13, "-1 * cs_rank(ts_cov(cs_rank(close), cs_rank(volume), 5))"),
    (14, "(-1 * cs_rank(delta((close / delay(close, 1)) - 1, 3))) * ts_corr(open, volume, 10)"),
    (15, "-1 * ts_sum(cs_rank(ts_corr(cs_rank(high), cs_rank(volume), 3)), 3)"),
    (16, "-1 * cs_rank(ts_cov(cs_rank(high), cs_rank(volume), 5))"),
    (17, "((-1 * cs_rank(ts_rank(close, 10))) * cs_rank(delta(delta(close, 1), 1))) * cs_rank(ts_rank(volume / ts_mean(volume, 20), 5))"),
    (18, "-1 * cs_rank((ts_std(abs(close - open), 5) + (close - open)) + ts_corr(close, open, 10))"),
    (19, "(-1 * sign((close - delay(close, 7)) + delta(close, 7))) * (1 + cs_rank(1 + ts_sum((close / delay(close, 1)) - 1, 250)))"),
    (20, "((-1 * cs_rank(open - delay(high, 1))) * cs_rank(open - delay(close, 1))) * cs_rank(open - delay(low, 1))"),
    (21, "where(lt((ts_sum(close, 8) / 8) + ts_std(close, 8), ts_sum(close, 2) / 2), -1 * 1, where(lt(ts_sum(close, 2) / 2, (ts_sum(close, 8) / 8) - ts_std(close, 8)), 1, where(emax(lt(1, volume / ts_mean(volume, 20)), eq(volume / ts_mean(volume, 20), 1)), 1, -1 * 1)))"),
    (22, "-1 * (delta(ts_corr(high, volume, 5), 5) * cs_rank(ts_std(close, 20)))"),
    (23, "where(lt(ts_sum(high, 20) / 20, high), -1 * delta(high, 2), 0)"),
    (24, "where(emax(lt(delta(ts_sum(close, 100) / 100, 100) / delay(close, 100), 0.05), eq(delta(ts_sum(close, 100) / 100, 100) / delay(close, 100), 0.05)), -1 * (close - ts_min(close, 100)), -1 * delta(close, 3))"),
    (25, "cs_rank((((-1 * ((close / delay(close, 1)) - 1)) * ts_mean(volume, 20)) * vwap) * (high - close))"),
    (26, "-1 * ts_max(ts_corr(ts_rank(volume, 5), ts_rank(high, 5), 5), 3)"),
    (27, "where(lt(0.5, cs_rank(ts_sum(ts_corr(cs_rank(volume), cs_rank(vwap), 6), 2) / 2)), -1 * 1, 1)"),
    (28, "cs_scale((ts_corr(ts_mean(volume, 20), low, 5) + ((high + low) / 2)) - close)"),
    (29, "ts_min(ts_product(cs_rank(cs_rank(cs_scale(log(ts_sum(ts_min(cs_rank(cs_rank(-1 * cs_rank(delta(close - 1, 5)))), 2), 1))))), 1), 5) + ts_rank(delay(-1 * ((close / delay(close, 1)) - 1), 6), 5)"),
    (30, "((1 - cs_rank((sign(close - delay(close, 1)) + sign(delay(close, 1) - delay(close, 2))) + sign(delay(close, 2) - delay(close, 3)))) * ts_sum(volume, 5)) / ts_sum(volume, 20)"),
    (31, "(cs_rank(cs_rank(cs_rank(ts_decay_linear(-1 * cs_rank(cs_rank(delta(close, 10))), 10)))) + cs_rank(-1 * delta(close, 3))) + sign(cs_scale(ts_corr(ts_mean(volume, 20), low, 12)))"),
    (32, "cs_scale((ts_sum(close, 7) / 7) - close) + (20 * cs_scale(ts_corr(vwap, delay(close, 5), 230)))"),
    (33, "cs_rank(-1 * power(1 - (open / close), 1))"),
    (34, "cs_rank((1 - cs_rank(ts_std((close / delay(close, 1)) - 1, 2) / ts_std((close / delay(close, 1)) - 1, 5))) + (1 - cs_rank(delta(close, 1))))"),
    (35, "(ts_rank(volume, 32) * (1 - ts_rank((close + high) - low, 16))) * (1 - ts_rank((close / delay(close, 1)) - 1, 32))"),
    (36, "((((2.21 * cs_rank(ts_corr(close - open, delay(volume, 1), 15))) + (0.7 * cs_rank(open - close))) + (0.73 * cs_rank(ts_rank(delay(-1 * ((close / delay(close, 1)) - 1), 6), 5)))) + cs_rank(abs(ts_corr(vwap, ts_mean(volume, 20), 6)))) + (0.6 * cs_rank(((ts_sum(close, 200) / 200) - open) * (close - open)))"),
    (37, "cs_rank(ts_corr(delay(open - close, 1), close, 200)) + cs_rank(open - close)"),
    (38, "(-1 * cs_rank(ts_rank(close, 10))) * cs_rank(close / open)"),
    (39, "(-1 * cs_rank(delta(close, 7) * (1 - cs_rank(ts_decay_linear(volume / ts_mean(volume, 20), 9))))) * (1 + cs_rank(ts_sum((close / delay(close, 1)) - 1, 250)))"),
    (40, "(-1 * cs_rank(ts_std(high, 10))) * ts_corr(high, volume, 10)"),
    (41, "power(high * low, 0.5) - vwap"),
    (42, "cs_rank(vwap - close) / cs_rank(vwap + close)"),
    (43, "ts_rank(volume / ts_mean(volume, 20), 20) * ts_rank(-1 * delta(close, 7), 8)"),
    (44, "-1 * ts_corr(high, cs_rank(volume), 5)"),
    (45, "-1 * ((cs_rank(ts_sum(delay(close, 5), 20) / 20) * ts_corr(close, volume, 2)) * cs_rank(ts_corr(ts_sum(close, 5), ts_sum(close, 20), 2)))"),
    (46, "where(lt(0.25, ((delay(close, 20) - delay(close, 10)) / 10) - ((delay(close, 10) - close) / 10)), -1 * 1, where(lt(((delay(close, 20) - delay(close, 10)) / 10) - ((delay(close, 10) - close) / 10), 0), 1, (-1 * 1) * (close - delay(close, 1))))"),
    (47, "(((cs_rank(1 / close) * volume) / ts_mean(volume, 20)) * ((high * cs_rank(high - close)) / (ts_sum(high, 5) / 5))) - cs_rank(vwap - delay(vwap, 5))"),
    (49, "where(lt(((delay(close, 20) - delay(close, 10)) / 10) - ((delay(close, 10) - close) / 10), -1 * 0.1), 1, (-1 * 1) * (close - delay(close, 1)))"),
    (50, "-1 * ts_max(cs_rank(ts_corr(cs_rank(volume), cs_rank(vwap), 5)), 5)"),
    (51, "where(lt(((delay(close, 20) - delay(close, 10)) / 10) - ((delay(close, 10) - close) / 10), -1 * 0.05), 1, (-1 * 1) * (close - delay(close, 1)))"),
    (52, "(((-1 * ts_min(low, 5)) + delay(ts_min(low, 5), 5)) * cs_rank((ts_sum((close / delay(close, 1)) - 1, 240) - ts_sum((close / delay(close, 1)) - 1, 20)) / 220)) * ts_rank(volume, 5)"),
    (53, "-1 * delta(((close - low) - (high - close)) / (close - low), 9)"),
    (54, "(-1 * ((low - close) * power(open, 5))) / ((low - high) * power(close, 5))"),
    (55, "-1 * ts_corr(cs_rank((close - ts_min(low, 12)) / (ts_max(high, 12) - ts_min(low, 12))), cs_rank(volume), 6)"),
    (57, "0 - (1 * ((close - vwap) / ts_decay_linear(cs_rank(ts_argmax(close, 30)), 2)))"),
    (60, "0 - (1 * ((2 * cs_scale(cs_rank((((close - low) - (high - close)) / (high - low)) * volume))) - cs_scale(cs_rank(ts_argmax(close, 10)))))"),
    (61, "lt(cs_rank(vwap - ts_min(vwap, 16)), cs_rank(ts_corr(vwap, ts_mean(volume, 180), 17)))"),
    (62, "lt(cs_rank(ts_corr(vwap, ts_sum(ts_mean(volume, 20), 22), 9)), cs_rank(lt(cs_rank(open) + cs_rank(open), cs_rank((high + low) / 2) + cs_rank(high)))) * -1"),
    (64, "lt(cs_rank(ts_corr(ts_sum((open * 0.178404) + (low * (1 - 0.178404)), 12), ts_sum(ts_mean(volume, 120), 12), 16)), cs_rank(delta((((high + low) / 2) * 0.178404) + (vwap * (1 - 0.178404)), 3))) * -1"),
    (65, "lt(cs_rank(ts_corr((open * 0.00817205) + (vwap * (1 - 0.00817205)), ts_sum(ts_mean(volume, 60), 8), 6)), cs_rank(open - ts_min(open, 13))) * -1"),
    (66, "(cs_rank(ts_decay_linear(delta(vwap, 3), 7)) + ts_rank(ts_decay_linear((((low * 0.96633) + (low * (1 - 0.96633))) - vwap) / (open - ((high + low) / 2)), 11), 6)) * -1"),
    (68, "lt(ts_rank(ts_corr(cs_rank(high), cs_rank(ts_mean(volume, 15)), 8), 13), cs_rank(delta((close * 0.518371) + (low * (1 - 0.518371)), 1))) * -1"),
    (71, "emax(ts_rank(ts_decay_linear(ts_corr(ts_rank(close, 3), ts_rank(ts_mean(volume, 180), 12), 18), 4), 15), ts_rank(ts_decay_linear(power(cs_rank((low + open) - (vwap + vwap)), 2), 16), 4))"),
    (72, "cs_rank(ts_decay_linear(ts_corr((high + low) / 2, ts_mean(volume, 40), 8), 10)) / cs_rank(ts_decay_linear(ts_corr(ts_rank(vwap, 3), ts_rank(volume, 18), 6), 2))"),
    (73, "emax(cs_rank(ts_decay_linear(delta(vwap, 4), 2)), ts_rank(ts_decay_linear((delta((open * 0.147155) + (low * (1 - 0.147155)), 2) / ((open * 0.147155) + (low * (1 - 0.147155)))) * -1, 3), 16)) * -1"),
    (74, "lt(cs_rank(ts_corr(close, ts_sum(ts_mean(volume, 30), 37), 15)), cs_rank(ts_corr(cs_rank((high * 0.0261661) + (vwap * (1 - 0.0261661))), cs_rank(volume), 11))) * -1"),
    (75, "lt(cs_rank(ts_corr(vwap, volume, 4)), cs_rank(ts_corr(cs_rank(low), cs_rank(ts_mean(volume, 50)), 12)))"),
    (77, "emin(cs_rank(ts_decay_linear((((high + low) / 2) + high) - (vwap + high), 20)), cs_rank(ts_decay_linear(ts_corr((high + low) / 2, ts_mean(volume, 40), 3), 5)))"),
    (78, "power(cs_rank(ts_corr(ts_sum((low * 0.352233) + (vwap * (1 - 0.352233)), 19), ts_sum(ts_mean(volume, 40), 19), 6)), cs_rank(ts_corr(cs_rank(vwap), cs_rank(volume), 5)))"),
    (81, "lt(cs_rank(log(ts_product(cs_rank(power(cs_rank(ts_corr(vwap, ts_sum(ts_mean(volume, 10), 49), 8)), 4)), 14))), cs_rank(ts_corr(cs_rank(vwap), cs_rank(volume), 5))) * -1"),
    (83, "(cs_rank(delay((high - low) / (ts_sum(close, 5) / 5), 2)) * cs_rank(cs_rank(volume))) / (((high - low) / (ts_sum(close, 5) / 5)) / (vwap - close))"),
    (84, "signed_power(ts_rank(vwap - ts_max(vwap, 15), 20), delta(close, 4))"),
    (85, "power(cs_rank(ts_corr((high * 0.876703) + (close * (1 - 0.876703)), ts_mean(volume, 30), 9)), cs_rank(ts_corr(ts_rank((high + low) / 2, 3), ts_rank(volume, 10), 7)))"),
    (86, "lt(ts_rank(ts_corr(close, ts_sum(ts_mean(volume, 20), 14), 6), 20), cs_rank((open + close) - (vwap + open))) * -1"),
    (88, "emin(cs_rank(ts_decay_linear((cs_rank(open) + cs_rank(low)) - (cs_rank(high) + cs_rank(close)), 8)), ts_rank(ts_decay_linear(ts_corr(ts_rank(close, 8), ts_rank(ts_mean(volume, 60), 20), 8), 6), 2))"),
    (92, "emin(ts_rank(ts_decay_linear(lt(((high + low) / 2) + close, low + open), 14), 18), ts_rank(ts_decay_linear(ts_corr(cs_rank(low), cs_rank(ts_mean(volume, 30)), 7), 6), 6))"),
    (94, "power(cs_rank(vwap - ts_min(vwap, 11)), ts_rank(ts_corr(ts_rank(vwap, 19), ts_rank(ts_mean(volume, 60), 4), 18), 2)) * -1"),
    (95, "lt(cs_rank(open - ts_min(open, 12)), ts_rank(power(cs_rank(ts_corr(ts_sum((high + low) / 2, 19), ts_sum(ts_mean(volume, 40), 19), 12)), 5), 11))"),
    (96, "emax(ts_rank(ts_decay_linear(ts_corr(cs_rank(vwap), cs_rank(volume), 3), 4), 8), ts_rank(ts_decay_linear(ts_argmax(ts_corr(ts_rank(close, 7), ts_rank(ts_mean(volume, 60), 4), 3), 12), 14), 13)) * -1"),
    (98, "cs_rank(ts_decay_linear(ts_corr(vwap, ts_sum(ts_mean(volume, 5), 26), 4), 7)) - cs_rank(ts_decay_linear(ts_rank(ts_argmin(ts_corr(cs_rank(open), cs_rank(ts_mean(volume, 15)), 20), 8), 6), 8))"),
    (99, "lt(cs_rank(ts_corr(ts_sum((high + low) / 2, 19), ts_sum(ts_mean(volume, 60), 19), 8)), cs_rank(ts_corr(low, volume, 6))) * -1"),
    (101, "(close - open) / ((high - low) + 0.001)"),
)
NOT_PORTED: dict[int, str] = {
    48: NOT_PORTABLE_INDUSTRY,
    56: NOT_PORTABLE_MARKET_CAP,
    58: NOT_PORTABLE_INDUSTRY,
    59: NOT_PORTABLE_INDUSTRY,
    63: NOT_PORTABLE_INDUSTRY,
    67: NOT_PORTABLE_INDUSTRY,
    69: NOT_PORTABLE_INDUSTRY,
    70: NOT_PORTABLE_INDUSTRY,
    76: NOT_PORTABLE_INDUSTRY,
    79: NOT_PORTABLE_INDUSTRY,
    80: NOT_PORTABLE_INDUSTRY,
    82: NOT_PORTABLE_INDUSTRY,
    87: NOT_PORTABLE_INDUSTRY,
    89: NOT_PORTABLE_INDUSTRY,
    90: NOT_PORTABLE_INDUSTRY,
    91: NOT_PORTABLE_INDUSTRY,
    93: NOT_PORTABLE_INDUSTRY,
    97: NOT_PORTABLE_INDUSTRY,
    100: NOT_PORTABLE_INDUSTRY,
}
# END EXPRESSIONS

# Ported, but without a value on any day of the research stores (measured 2026-11-12 on factor values, no return
# read). A window of this language needs every day; formula 96 takes, over twelve days, the position of the
# highest three-day correlation of two short time-series ranks, and such a correlation is undefined whenever one
# of the ranks stays put for three days - too often for twelve days in a row to have it. The transpilation stays
# above as the faithful one; the feature set leaves it out.
NEVER_VALUED: tuple[int, ...] = (96,)
