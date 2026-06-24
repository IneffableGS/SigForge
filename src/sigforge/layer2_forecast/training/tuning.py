from __future__ import annotations

from dataclasses import dataclass


@dataclass
class TuneResult:
    best_params: dict
    best_score: float
    backend: str = "lightgbm"


LIGHTGBM_PARAM_GRID: list[dict] = [
    {"n_estimators": 50, "max_depth": 3, "learning_rate": 0.1, "num_leaves": 15},
    {"n_estimators": 80, "max_depth": 4, "learning_rate": 0.08, "num_leaves": 31},
    {"n_estimators": 100, "max_depth": 5, "learning_rate": 0.05, "num_leaves": 31},
]


def tune_lightgbm(
    x_train: list[list[float]],
    y_train: list[int],
    x_val: list[list[float]],
    y_val: list[int],
) -> TuneResult:
    try:
        import lightgbm as lgb
    except ImportError as exc:
        raise ImportError("lightgbm not installed; pip install sigforge[prediction]") from exc

    best_params: dict = LIGHTGBM_PARAM_GRID[0]
    best_score = -1.0
    for params in LIGHTGBM_PARAM_GRID:
        model = lgb.LGBMClassifier(
            random_state=42,
            verbose=-1,
            **params,
        )
        model.fit(x_train, y_train)
        preds = model.predict(x_val)
        score = sum(int(p == y) for p, y in zip(preds, y_val, strict=True)) / max(len(y_val), 1)
        if score > best_score:
            best_score = score
            best_params = params

    return TuneResult(best_params=best_params, best_score=best_score)
