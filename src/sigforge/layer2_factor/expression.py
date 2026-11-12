"""Restricted factor expressions: parse, canonical form, static analysis, evaluation (research only).

A factor library entry may give an expression instead of naming a factor the panel code computes
(owner decision HG-FACTOR-PROPOSAL-1111). This module is the core; the fields and operators an expression
may use live in versioned sets (``expression_sets/v1.py`` ...), loaded by the naming convention, so a new
operator is a new set module and never an edit of this file. (The one edit since: a function may take more
than one series, ``Function.series``, for set ``v2``; every ``v1`` expression keeps its canonical form and hash.
A second one: ``parse`` takes ``limits``, so a curated feature set may hold a longer formula than a proposal
typed into the form; the default limits and every existing hash are unchanged.)

**Point-in-time by construction.** Every field is a daily series. Evaluation works on matrices of shape
``days x symbols`` and row ``D`` of a result uses rows ``D`` and earlier only: ``delay`` and the window
operators take positive whole numbers, nothing else moves along the time axis, and no syntax reaches a later
row. The factor value at a timestamp ``t`` (00:00 UTC of a day) is row ``t - 1 day`` of the result, so the
value never reads the day it is scored on. ``lookback_days`` is the number of days before ``t`` it reads.

**Missing stays missing.** A window needs every day unless ``min_obs`` says otherwise; a division by zero,
the log of a non-positive number and any non-finite result are missing, never zero.

**Not ``eval``.** The text is parsed with ``ast`` and converted node by node: binary ``+ - * /``, unary minus,
calls to the set's functions with positional arguments (the function's series first, then whole numbers for a
lag or a window), the set's field names and finite numeric constants.
Everything else (attributes, subscripts, comparisons, keywords, strings, unknown names) is rejected.
"""
from __future__ import annotations

import ast
import hashlib
import importlib
import math
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np

MAX_CHARS = 200
MAX_NODES = 30
MAX_DEPTH = 6  # nested function calls
MAX_WINDOW = 365
KIND_ELEMENTWISE, KIND_LAG, KIND_WINDOW, KIND_CROSS_SECTION = "elementwise", "lag", "window", "cross_section"
KINDS = (KIND_ELEMENTWISE, KIND_LAG, KIND_WINDOW, KIND_CROSS_SECTION)
# Data families from the least to the most restrictive window (weekly_discovery.FAMILY_START).
FAMILY_ORDER = ("price", "funding", "derivative_metrics")
SETS_PACKAGE = "sigforge.layer2_factor.expression_sets"
CORE_RELPATH = "src/sigforge/layer2_factor/expression.py"
_SET_VERSION = re.compile(r"^v[0-9]+$")
_BINARY = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/"}


@dataclass(frozen=True)
class Limits:
    """How large an expression may be. The defaults bound what a person proposes through the form."""

    max_chars: int = MAX_CHARS
    max_nodes: int = MAX_NODES
    max_depth: int = MAX_DEPTH


DEFAULT_LIMITS = Limits()


class ExpressionError(ValueError):
    """An expression the language does not accept; ``code`` is stable, the message says where."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code


@dataclass(frozen=True)
class Field:
    family: str
    description: str


@dataclass(frozen=True)
class Function:
    kind: str
    impl: Callable[..., np.ndarray]
    description: str
    series: int = 1  # how many leading arguments are series (expressions); the numbers of the kind follow them


@dataclass(frozen=True)
class OperatorSet:
    version: str
    fields: Mapping[str, Field]
    functions: Mapping[str, Function]
    module: str


@dataclass(frozen=True)
class ParsedExpression:
    canonical: str
    set_version: str
    sha256: str
    fields: tuple[str, ...]
    families: tuple[str, ...]
    lookback_days: int
    nodes: int
    tree: tuple = field(repr=False, compare=False)


def set_relpath(version: str) -> str:
    """Repository path of an operator set's module (what a forward unit of an expression entry locks)."""
    if not isinstance(version, str) or not _SET_VERSION.match(version):
        raise ExpressionError("UNKNOWN_SET", f"not an operator set version: {version!r}")
    return f"src/sigforge/layer2_factor/expression_sets/{version}.py"


def load_operator_set(version: str) -> OperatorSet:
    """The fields and functions of one set version (``expression_sets/<version>.py``)."""
    set_relpath(version)
    try:
        module = importlib.import_module(f"{SETS_PACKAGE}.{version}")
    except ModuleNotFoundError as exc:
        raise ExpressionError("UNKNOWN_SET", f"no operator set {version!r}") from exc
    functions = dict(module.FUNCTIONS)
    for name, fn in functions.items():
        if fn.kind not in KINDS:
            raise ExpressionError("UNKNOWN_SET", f"{version}.{name} has an unknown kind {fn.kind!r}")
        if not isinstance(fn.series, int) or fn.series < 1:
            raise ExpressionError("UNKNOWN_SET", f"{version}.{name} must take at least one series")
    return OperatorSet(version=version, fields=dict(module.FIELDS), functions=functions, module=module.__name__)


def derive_family(families: Sequence[str]) -> str:
    """The family whose window governs an expression: the most restrictive one it reads."""
    known = [f for f in FAMILY_ORDER if f in set(families)]
    if not known or len(known) != len(set(families)):
        raise ExpressionError("BAD_ARGUMENT", f"unknown data family in {sorted(set(families))}")
    return known[-1]


def _number(value: Any) -> int | float:
    """A finite numeric constant; a whole float becomes an int so ``1`` and ``1.0`` have one canonical form."""
    try:
        ok = not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(float(value))
    except OverflowError:
        ok = False
    if not ok:
        raise ExpressionError("NOT_ALLOWED", f"only finite numbers are allowed as constants: {str(value)[:40]!r}")
    return int(value) if isinstance(value, float) and value.is_integer() and abs(value) < 2 ** 53 else value


def _whole(node: ast.expr, what: str, low: int, high: int) -> int:
    value = node.value if isinstance(node, ast.Constant) else None
    if isinstance(value, bool) or not isinstance(value, int):
        raise ExpressionError("BAD_ARGUMENT", f"{what} must be a whole number written as a literal")
    if not low <= value <= high:
        raise ExpressionError("BAD_ARGUMENT", f"{what} must be between {low} and {high}: {value}")
    return value


class _Converter:
    """ast -> a small tuple tree of the accepted node kinds; counts nodes and call nesting on the way."""

    def __init__(self, ops: OperatorSet, limits: Limits = DEFAULT_LIMITS) -> None:
        self.ops = ops
        self.limits = limits
        self.nodes = 0

    def convert(self, node: ast.AST, depth: int = 0) -> tuple:
        self.nodes += 1
        if self.nodes > self.limits.max_nodes:
            raise ExpressionError("TOO_COMPLEX", f"more than {self.limits.max_nodes} nodes")
        if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
            return ("bin", _BINARY[type(node.op)], self.convert(node.left, depth), self.convert(node.right, depth))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            inner = self.convert(node.operand, depth)
            return ("const", -inner[1]) if inner[0] == "const" else ("neg", inner)
        if isinstance(node, ast.Constant):
            return ("const", _number(node.value))
        if isinstance(node, ast.Name):
            if node.id not in self.ops.fields:
                raise ExpressionError("UNKNOWN_NAME", f"{node.id!r} is not a field of set {self.ops.version}")
            return ("field", node.id)
        if isinstance(node, ast.Call):
            return self._call(node, depth + 1)
        raise ExpressionError("NOT_ALLOWED", f"{type(node).__name__} is not part of the language")

    def _call(self, node: ast.Call, depth: int) -> tuple:
        if depth > self.limits.max_depth:
            raise ExpressionError("TOO_COMPLEX", f"functions nested deeper than {self.limits.max_depth}")
        if not isinstance(node.func, ast.Name) or node.keywords or any(isinstance(a, ast.Starred) for a in node.args):
            raise ExpressionError("NOT_ALLOWED", "a call is a function name with positional arguments")
        name = node.func.id
        fn = self.ops.functions.get(name)
        if fn is None:
            raise ExpressionError("UNKNOWN_NAME", f"{name!r} is not a function of set {self.ops.version}")
        if not node.args:
            raise ExpressionError("BAD_ARGUMENT", f"{name} needs an argument")
        what = "a series" if fn.series == 1 else f"{fn.series} series"
        if len(node.args) < fn.series:
            raise ExpressionError("BAD_ARGUMENT", f"{name} takes {what}")
        extra = node.args[fn.series:]
        if fn.kind in (KIND_ELEMENTWISE, KIND_CROSS_SECTION):
            if extra:
                raise ExpressionError("BAD_ARGUMENT", f"{name} takes one argument" if fn.series == 1
                                      else f"{name} takes {what} and nothing else")
            numbers: tuple[int, ...] = ()
        elif fn.kind == KIND_LAG:
            if len(extra) != 1:
                raise ExpressionError("BAD_ARGUMENT", f"{name} takes {what} and a number of days")
            numbers = (_whole(extra[0], f"the days of {name}", 1, MAX_WINDOW),)
        else:
            if len(extra) not in (1, 2):
                raise ExpressionError("BAD_ARGUMENT", f"{name} takes {what}, a window and an optional min_obs")
            window = _whole(extra[0], f"the window of {name}", 1, MAX_WINDOW)
            numbers = (window,) if len(extra) == 1 else (window, _whole(extra[1], f"min_obs of {name}", 1, window))
        return ("call", name, tuple(self.convert(arg, depth) for arg in node.args[:fn.series]), numbers)


def _text(node: tuple) -> str:
    kind = node[0]
    if kind == "field":
        return node[1]
    if kind == "const":
        return repr(node[1])
    if kind == "neg":
        return f"(-{_text(node[1])})"
    if kind == "bin":
        return f"({_text(node[2])} {node[1]} {_text(node[3])})"
    return f"{node[1]}({', '.join([*map(_bare, node[2]), *map(str, node[3])])})"


def _bare(node: tuple) -> str:
    """``_text`` without the outer brackets where nothing can bind tighter: the whole expression, an argument."""
    text = _text(node)
    return text[1:-1] if node[0] in ("bin", "neg") else text


def _fields(node: tuple, out: list[str]) -> list[str]:
    kind = node[0]
    if kind == "field" and node[1] not in out:
        out.append(node[1])
    elif kind == "neg":
        _fields(node[1], out)
    elif kind == "bin":
        _fields(node[2], out)
        _fields(node[3], out)
    elif kind == "call":
        for series in node[2]:
            _fields(series, out)
    return out


def _lookback(node: tuple, ops: OperatorSet) -> int:
    kind = node[0]
    if kind == "field":
        return 1
    if kind == "const":
        return 0
    if kind == "neg":
        return _lookback(node[1], ops)
    if kind == "bin":
        return max(_lookback(node[2], ops), _lookback(node[3], ops))
    inner = max(_lookback(series, ops) for series in node[2])
    fn = ops.functions[node[1]]
    if fn.kind == KIND_LAG:
        return inner + node[3][0]
    return inner + node[3][0] - 1 if fn.kind == KIND_WINDOW else inner


def parse(expression: str, *, set_version: str = "v1", limits: Limits = DEFAULT_LIMITS) -> ParsedExpression:
    """Check ``expression`` against the language and the set, and return its canonical form and static facts."""
    ops = load_operator_set(set_version)
    if not isinstance(expression, str) or not expression.strip():
        raise ExpressionError("SYNTAX", "the expression is empty")
    if len(expression) > limits.max_chars:
        raise ExpressionError("TOO_LONG", f"more than {limits.max_chars} characters")
    try:
        module = ast.parse(expression.strip(), mode="eval")
    except (SyntaxError, ValueError, RecursionError) as exc:
        raise ExpressionError("SYNTAX", str(exc).splitlines()[0]) from exc
    converter = _Converter(ops, limits)
    tree = converter.convert(module.body)
    names = tuple(_fields(tree, []))
    if not names:
        raise ExpressionError("NO_FIELD", "the expression reads no field")
    canonical = _bare(tree)
    families = tuple(f for f in FAMILY_ORDER if f in {ops.fields[n].family for n in names})
    digest = hashlib.sha256(f"{set_version}\n{canonical}".encode()).hexdigest()
    return ParsedExpression(canonical=canonical, set_version=set_version, sha256=digest, fields=names,
                            families=families, lookback_days=_lookback(tree, ops), nodes=converter.nodes, tree=tree)


def _finite(values: np.ndarray) -> np.ndarray:
    return np.where(np.isfinite(values), values, np.nan)


def evaluate(parsed: ParsedExpression, data: Mapping[str, np.ndarray], *,
             universe: np.ndarray | None = None) -> np.ndarray:
    """The expression over ``data`` (field -> ``days x symbols`` matrix, NaN = missing).

    Row ``D`` of the result uses rows ``D`` and earlier only. ``universe`` (same shape, boolean) limits the
    cross-sectional functions to the symbols in the universe that day; without it every column counts.
    """
    ops = load_operator_set(parsed.set_version)
    shapes = {np.asarray(data[name]).shape for name in parsed.fields}
    if len(shapes) != 1 or len(next(iter(shapes))) != 2:
        raise ValueError(f"the fields must be days x symbols matrices of one shape: {sorted(shapes)}")
    shape = next(iter(shapes))
    if universe is not None and np.asarray(universe).shape != shape:
        raise ValueError("the universe mask must have the shape of the fields")

    def matrix(value: Any) -> np.ndarray:
        return value if isinstance(value, np.ndarray) else np.full(shape, float(value))

    def run(node: tuple) -> Any:
        kind = node[0]
        if kind == "field":
            return np.asarray(data[node[1]], dtype=float)
        if kind == "const":
            return np.float64(node[1])  # numpy arithmetic: a division by zero is missing, not an exception
        if kind == "neg":
            return -run(node[1])
        if kind == "bin":
            a, b = run(node[2]), run(node[3])
            with np.errstate(all="ignore"):
                out = a + b if node[1] == "+" else a - b if node[1] == "-" else a * b if node[1] == "*" else a / b
            return _finite(out) if isinstance(out, np.ndarray) else (out if np.isfinite(out) else np.float64("nan"))
        fn = ops.functions[node[1]]
        xs = [matrix(run(series)) for series in node[2]]
        with np.errstate(all="ignore"):
            out = fn.impl(*xs, universe=universe) if fn.kind == KIND_CROSS_SECTION else fn.impl(*xs, *node[3])
        return _finite(np.asarray(out, dtype=float))

    return _finite(matrix(run(parsed.tree)))
