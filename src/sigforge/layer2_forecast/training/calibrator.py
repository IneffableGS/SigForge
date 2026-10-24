from __future__ import annotations

from dataclasses import dataclass


@dataclass
class IsotonicCalibrator:
    """Probability calibrator fitted on out-of-sample raw scores."""

    _x: list[float] | None = None
    _calibrator: object | None = None

    def fit(self, raw_probs: list[float], y_true: list[int]) -> IsotonicCalibrator:
        if len(raw_probs) < 5:
            self._calibrator = None
            return self
        try:
            from sklearn.isotonic import IsotonicRegression
        except ImportError as exc:
            raise ImportError("scikit-learn not installed; pip install sigforge[prediction]") from exc
        model = IsotonicRegression(out_of_bounds="clip")
        model.fit(raw_probs, y_true)
        self._calibrator = model
        self._x = list(raw_probs)
        return self

    def transform(self, prob: float) -> float:
        if self._calibrator is None:
            return prob
        return float(self._calibrator.predict([prob])[0])

    def transform_batch(self, probs: list[float]) -> list[float]:
        if self._calibrator is None:
            return list(probs)
        return [float(x) for x in self._calibrator.predict(probs)]


def expanding_calibrated(raw_probs: list[float], y_true: list[int]) -> list[float]:
    """Out-of-sample calibrated probabilities for reporting.

    Point k is calibrated by a calibrator fitted on points 0..k-1 only (raw while
    fewer than 5 earlier points exist), so a reported metric never uses the
    point's own label. Deployment still uses a calibrator fitted on all points.
    """
    return [
        IsotonicCalibrator().fit(raw_probs[:k], y_true[:k]).transform(prob)
        for k, prob in enumerate(raw_probs)
    ]


@dataclass
class CalibratedClassifier:
    """Classifier + optional isotonic calibrator for inference."""

    classifier: object
    calibrator: IsotonicCalibrator | None = None

    def predict_proba(self, x: list[list[float]]) -> list[list[float]]:
        raw = self.classifier.predict_proba(x)
        if self.calibrator is None:
            return [list(row) for row in raw]
        calibrated: list[list[float]] = []
        for row in raw:
            if len(row) == 1:
                up = self.calibrator.transform(float(row[0]))
                calibrated.append([1.0 - up, up])
            else:
                up = self.calibrator.transform(float(row[1]))
                calibrated.append([1.0 - up, up])
        return calibrated
