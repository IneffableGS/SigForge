from __future__ import annotations


def compress_tool_trace(trace: list[dict] | None, *, limit: int = 3) -> str:
    if not trace:
        return ""
    parts: list[str] = []
    for item in trace[:limit]:
        name = item.get("name", "?")
        ok = "ok" if item.get("ok") else "fail"
        summary = item.get("summary") or item.get("error") or ""
        parts.append(f"{name}:{ok}" + (f"({summary})" if summary else ""))
    return "; ".join(parts)[:200]
