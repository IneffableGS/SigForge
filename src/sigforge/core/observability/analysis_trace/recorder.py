from __future__ import annotations

import json
import logging
from typing import Any, Protocol, runtime_checkable

from sigforge.core.observability.analysis_trace.models import (
    SpanKind,
    SpanRecord,
    TierPolicy,
    _new_id,
    _utc_now_iso,
)
from sigforge.core.observability.analysis_trace.store import AnalysisTraceStore

logger = logging.getLogger(__name__)


@runtime_checkable
class TraceRecorderProtocol(Protocol):
    @property
    def capture_calc(self) -> bool: ...

    def start_span(
        self,
        kind: SpanKind,
        name: str,
        *,
        parent_span_id: str | None = None,
        attrs: dict[str, Any] | None = None,
    ) -> str: ...

    def end_span(
        self,
        span_id: str,
        *,
        status: str = "ok",
        attrs: dict[str, Any] | None = None,
    ) -> None: ...

    def put_json_artifact(
        self,
        span_id: str,
        obj: Any,
        *,
        media_type: str = "application/json",
        tier_policy: TierPolicy = TierPolicy.PROMOTE_TO_COLD,
    ) -> str: ...

    def put_text_artifact(
        self,
        span_id: str,
        text: str,
        *,
        media_type: str = "text/plain",
        tier_policy: TierPolicy = TierPolicy.PROMOTE_TO_COLD,
    ) -> str: ...

    def record_calc_steps(
        self,
        span_id: str,
        steps: list[dict[str, Any]],
        *,
        tier_policy: TierPolicy = TierPolicy.HOT_ONLY,
    ) -> str | None: ...

    def finalize(
        self,
        *,
        status: str = "ok",
        decision_summary: dict[str, Any],
    ) -> None: ...


class NullRecorder:
    """No-op recorder used when tracing is disabled or unbound."""

    @property
    def capture_calc(self) -> bool:
        return False

    def start_span(
        self,
        kind: SpanKind,
        name: str,
        *,
        parent_span_id: str | None = None,
        attrs: dict[str, Any] | None = None,
    ) -> str:
        return ""

    def end_span(
        self,
        span_id: str,
        *,
        status: str = "ok",
        attrs: dict[str, Any] | None = None,
    ) -> None:
        return None

    def put_json_artifact(
        self,
        span_id: str,
        obj: Any,
        *,
        media_type: str = "application/json",
        tier_policy: TierPolicy = TierPolicy.PROMOTE_TO_COLD,
    ) -> str:
        return ""

    def put_text_artifact(
        self,
        span_id: str,
        text: str,
        *,
        media_type: str = "text/plain",
        tier_policy: TierPolicy = TierPolicy.PROMOTE_TO_COLD,
    ) -> str:
        return ""

    def record_calc_steps(
        self,
        span_id: str,
        steps: list[dict[str, Any]],
        *,
        tier_policy: TierPolicy = TierPolicy.HOT_ONLY,
    ) -> str | None:
        return None

    def finalize(
        self,
        *,
        status: str = "ok",
        decision_summary: dict[str, Any],
    ) -> None:
        return None


class TraceRecorder:
    """High-level span/artifact writer over AnalysisTraceStore."""

    def __init__(
        self,
        store: AnalysisTraceStore,
        trace_id: str,
        *,
        capture_llm: bool = True,
        capture_tool: bool = True,
        capture_calc: bool = True,
        max_artifact_bytes: int = 2_000_000,
        max_calc_steps: int = 200,
    ) -> None:
        self._store = store
        self._trace_id = trace_id
        self._capture_llm = capture_llm
        self._capture_tool = capture_tool
        self._capture_calc = capture_calc
        self._max_artifact_bytes = max_artifact_bytes
        self._max_calc_steps = max_calc_steps
        self._partial = False
        self._spans: dict[str, SpanRecord] = {}

    @property
    def capture_calc(self) -> bool:
        return self._capture_calc

    def start_span(
        self,
        kind: SpanKind,
        name: str,
        *,
        parent_span_id: str | None = None,
        attrs: dict[str, Any] | None = None,
    ) -> str:
        span_id = _new_id()
        span = SpanRecord(
            span_id=span_id,
            trace_id=self._trace_id,
            parent_span_id=parent_span_id,
            kind=kind,
            name=name,
            status="running",
            attrs=dict(attrs or {}),
        )
        try:
            self._store.upsert_span(span)
            self._spans[span_id] = span
        except Exception:
            self._partial = True
            logger.exception("analysis trace start_span failed trace=%s name=%s", self._trace_id, name)
        return span_id

    def end_span(
        self,
        span_id: str,
        *,
        status: str = "ok",
        attrs: dict[str, Any] | None = None,
    ) -> None:
        span = self._spans.get(span_id)
        if span is None:
            return
        merged_attrs = {**span.attrs, **(attrs or {})}
        updated = span.model_copy(
            update={
                "status": status,
                "ended_at": _utc_now_iso(),
                "attrs": merged_attrs,
            },
        )
        try:
            self._store.upsert_span(updated)
            self._spans[span_id] = updated
        except Exception:
            self._partial = True
            logger.exception("analysis trace end_span failed trace=%s span=%s", self._trace_id, span_id)

    def _remember_artifact_ref(self, span_id: str, artifact_id: str) -> None:
        if not span_id or not artifact_id:
            return
        span = self._spans.get(span_id)
        if span is None:
            return
        if artifact_id not in span.artifact_refs:
            span.artifact_refs.append(artifact_id)

    def put_json_artifact(
        self,
        span_id: str,
        obj: Any,
        *,
        media_type: str = "application/json",
        tier_policy: TierPolicy = TierPolicy.PROMOTE_TO_COLD,
    ) -> str:
        try:
            data = json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8")
            record = self._store.put_artifact(
                self._trace_id,
                media_type=media_type,
                data=data,
                tier_policy=tier_policy,
                span_id=span_id or None,
                max_bytes=self._max_artifact_bytes,
            )
            self._remember_artifact_ref(span_id, record.artifact_id)
            return record.artifact_id
        except Exception:
            self._partial = True
            logger.exception(
                "analysis trace put_json_artifact failed trace=%s span=%s",
                self._trace_id,
                span_id,
            )
            return ""

    def put_text_artifact(
        self,
        span_id: str,
        text: str,
        *,
        media_type: str = "text/plain",
        tier_policy: TierPolicy = TierPolicy.PROMOTE_TO_COLD,
    ) -> str:
        try:
            record = self._store.put_artifact(
                self._trace_id,
                media_type=media_type,
                data=text.encode("utf-8"),
                tier_policy=tier_policy,
                span_id=span_id or None,
                max_bytes=self._max_artifact_bytes,
            )
            self._remember_artifact_ref(span_id, record.artifact_id)
            return record.artifact_id
        except Exception:
            self._partial = True
            logger.exception(
                "analysis trace put_text_artifact failed trace=%s span=%s",
                self._trace_id,
                span_id,
            )
            return ""

    def record_calc_steps(
        self,
        span_id: str,
        steps: list[dict[str, Any]],
        *,
        tier_policy: TierPolicy = TierPolicy.HOT_ONLY,
    ) -> str | None:
        if not self._capture_calc:
            return None
        capped = steps[: self._max_calc_steps]
        artifact_id = self.put_json_artifact(span_id, {"steps": capped}, tier_policy=tier_policy)
        return artifact_id or None

    def finalize(
        self,
        *,
        status: str = "ok",
        decision_summary: dict[str, Any],
    ) -> None:
        final_status = "partial" if self._partial else status
        try:
            self._store.finalize_trace(
                self._trace_id,
                status=final_status,
                decision_summary=decision_summary,
            )
        except Exception:
            logger.exception("analysis trace finalize failed trace=%s", self._trace_id)
