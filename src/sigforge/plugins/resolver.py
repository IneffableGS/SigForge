from __future__ import annotations

from collections import defaultdict, deque

from sigforge.plugins.sdk.manifest import PluginManifest


class CycleError(ValueError):
    """Raised when plugin dependencies contain a cycle."""


def _dep_id(raw: str) -> str:
    return raw.split("@", 1)[0]


class DependencyResolver:
    def sort_activate_order(self, manifests: list[PluginManifest]) -> list[str]:
        ids = {m.plugin_id for m in manifests}
        indegree: dict[str, int] = {m.plugin_id: 0 for m in manifests}
        edges: dict[str, list[str]] = defaultdict(list)

        for manifest in manifests:
            for raw in manifest.dependencies:
                dep = _dep_id(raw)
                if dep not in ids:
                    continue
                edges[dep].append(manifest.plugin_id)
                indegree[manifest.plugin_id] += 1

        queue: deque[str] = deque(
            sorted(pid for pid, deg in indegree.items() if deg == 0)
        )
        order: list[str] = []
        while queue:
            node = queue.popleft()
            order.append(node)
            for nxt in sorted(edges[node]):
                indegree[nxt] -= 1
                if indegree[nxt] == 0:
                    queue.append(nxt)

        if len(order) != len(manifests):
            raise CycleError("cyclic plugin dependencies")
        return order
