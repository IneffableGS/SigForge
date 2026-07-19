"""Session Version Pinning — model/plugin/config refs (DRIFT-2 / C-M5-17)."""

from __future__ import annotations

from dataclasses import dataclass, field


def _ver(value: str | None) -> str:
    if value is None or str(value).strip() == "":
        return "unavailable"
    return str(value)


@dataclass
class SessionVersionPins:
    session_id: str
    correlation_id: str
    model_refs: list[dict[str, str]] = field(default_factory=list)
    plugin_refs: list[dict[str, str]] = field(default_factory=list)
    config_refs: list[dict[str, str]] = field(default_factory=list)

    def pin_model(self, name: str, version: str | None, *, source: str = "runtime") -> None:
        self.model_refs.append(
            {"name": name, "version": _ver(version), "source": source}
        )

    def pin_plugin(self, name: str, version: str | None, *, source: str = "host") -> None:
        self.plugin_refs.append(
            {"name": name, "version": _ver(version), "source": source}
        )

    def pin_config(self, name: str, version: str | None, *, source: str = "registry") -> None:
        self.config_refs.append(
            {"name": name, "version": _ver(version), "source": source}
        )

    def as_refs(self) -> dict[str, list[dict[str, str]]]:
        return {
            "model_refs": list(self.model_refs),
            "plugin_refs": list(self.plugin_refs),
            "config_refs": list(self.config_refs),
        }
