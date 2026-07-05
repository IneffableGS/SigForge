from __future__ import annotations


def neutralize_against_benchmark(
    factor_values: dict[str, float],
    benchmark_values: dict[str, float],
) -> dict[str, float]:
    """Cross-sectional OLS residual: factor ~ benchmark (e.g. BTC beta proxy)."""
    symbols = [s for s in factor_values if s in benchmark_values]
    if len(symbols) < 3:
        return dict(factor_values)

    xs = [float(benchmark_values[s]) for s in symbols]
    ys = [float(factor_values[s]) for s in symbols]
    x_mean = sum(xs) / len(xs)
    y_mean = sum(ys) / len(ys)
    var_x = sum((x - x_mean) ** 2 for x in xs)
    if var_x <= 1e-12:
        return {s: ys[i] - y_mean for i, s in enumerate(symbols)}

    cov = sum((xs[i] - x_mean) * (ys[i] - y_mean) for i in range(len(symbols)))
    beta = cov / var_x
    alpha = y_mean - beta * x_mean
    return {sym: float(factor_values[sym]) - (alpha + beta * float(benchmark_values[sym])) for sym in symbols}
