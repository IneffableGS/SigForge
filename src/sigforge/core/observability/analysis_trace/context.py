from __future__ import annotations

import contextvars

from sigforge.core.observability.analysis_trace.recorder import NullRecorder, TraceRecorderProtocol

_recorder: contextvars.ContextVar[TraceRecorderProtocol] = contextvars.ContextVar(
    "analysis_trace_recorder",
    default=NullRecorder(),
)


def get_recorder() -> TraceRecorderProtocol:
    return _recorder.get()


def bind_recorder(recorder: TraceRecorderProtocol):
    return _recorder.set(recorder)


def reset_recorder(token) -> None:
    _recorder.reset(token)
