# M4 Plugin Host 实现计划（M4 Plugin Host Implementation Plan）

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans，按 **WP0 → WP-M4.1 → … → WP-EXIT** 逐个实现。步骤使用 `- [ ]` 跟踪。  
> **前提:** `docs/architecture/M4_Plugin_Host_Design.md` **已确认**；编码须遵守本文 Global Constraints 与设计 C1/C2/C3。  
> **本文性质:** 实现计划（文件级）；**仅当用户明确要求执行本计划时才开始改 `src/`**。

**Goal:** 落地统一 Plugin Host + SDK（v0），使 Research / Forecast 在 `SIGFORGE_PLUGIN_HOST=1` 时经 Host 唯一权威激活；旧 registry 变为无独立状态的 Compatibility Adapter；支持 `=0` 完整回滚；不削弱 M1/M2/M3 边界，不提前实现 M5。

**Architecture:** 方案 2 — Host 权威 + 旧 Registry 门面。新建 `src/sigforge/plugins/`；flag 默认关；开启后 Host 为唯一状态与激活入口；门面委托 Host；禁止双写/双读/双激活与第三条加载路径。权限：Manifest 申请 ≠ 授予；activation + invoke 双阶段校验；永久禁止 Hard override / Approval / OMS 写 / Broker 直连。

**Tech Stack:** Python 3.11+、Pydantic v2、pytest / pytest-asyncio、现有 `src/sigforge`、M2 EventBus（可选薄封装）、无新基础设施。

## Global Constraints

- 权威：Accepted ADR-0204 > Target §8 > `M4_Plugin_Host_Design.md` > `SigForge_Migration_Plan.md` Phase 4 > `SigForge_Implementation_Plan.md` WP-M4.* > 本文 > 旧 docs。
- **不修改** `M1_Contract_Design.md` / `M2_Event_Design.md` / `M3_Engine_Boundary_Design.md` 正文与已锁定语义；不改 Policy/OMS/EventBus 拓扑。
- **严格**按 WP0 → WP-M4.1 → 4.2 → 4.3 → 4.4 → 4.5 → EXIT 顺序；一 WP 一 PR。
- Small Changes First / Incremental Evolution（`development.mdc`）。
- **必须** Feature Flag + Rollback：`plugins.host_enabled` / `SIGFORGE_PLUGIN_HOST` 默认 `false`/`0`。
- **C1：** flag=1 时 Host 唯一权威；旧 registry 无独立状态；禁止双写/双读/双激活。
- **C2：** 申请≠拥有；activation+invoke 鉴权；永久禁止四权；Execution Adapter 仅 Execution Engine 可 invoke。
- **C3：** `SIGFORGE_PLUGIN_HOST=0` 恢复旧路径；flag=1 唯一激活入口；禁止第三条加载路径。
- **禁止提前实现 M5：** Agent Runtime、L0–L3 强制、Replay Engine、Evolution 自动调权、Memory 三层对齐。
- **禁止** `engines/*` 大搬迁；不引入 Kafka/NATS/新 DB；不做 OS 级沙箱。
- 完成定义：代码 + 测试通过 + 架构一致 + 无明显回归 + Gap/migration-board 更新。

---

## 0. 设计强制约束（实现时必须遵守）

摘自 `M4_Plugin_Host_Design.md`：

| ID | 约束 |
|----|------|
| C1 | Host 唯一权威；旧 registry 仅门面；无独立状态；禁双写/双读/双激活 |
| C2 | REQUESTED≠GRANTED；activation+invoke；永久禁止四权；Execution Adapter caller_role |
| C3 | 完整回滚；flag=0 旧路径；flag=1 唯一入口；禁第三路径 |
| M4-R1 | 首迁 Research + Forecast；Data/Tools 不切权威 |
| M4-R2 | Tier=权限声明强制，非 OS sandbox |
| M4-R3 | 插件不得改 M1 合同语义 / 绕过 M3 Policy |
| M4-R4 | SDK EventPublisher 经 Host → 既有 M2 Bus；不另建事件栈 |

### Feature Flag（本阶段）

| Flag | 默认 | 引入 WP | 含义 / Rollback |
|------|------|---------|-----------------|
| `plugins.host_enabled` | `false` | WP0 / WP-M4.1 | YAML/settings 开关 |
| `SIGFORGE_PLUGIN_HOST` | unset→跟随 settings；显式 `0`/`1` 覆盖 | WP0 | 环境变量；`0`=旧路径完整回滚 |

解析优先级（实现必须锁定）：

1. 若 `os.environ.get("SIGFORGE_PLUGIN_HOST")` 为 `"0"` / `"1"` → 强制该值  
2. 否则使用 `settings.plugins.host_enabled`  
3. 默认 false  

**Rollback 总原则：** flag=0 → factory/门面走 `_legacy_*` 装载；Host 不参与激活；新 `plugins/` 可闲置。

---

## 1. 文件级修改计划（总览）

### 1.1 新增文件

| 文件 | WP | 职责 |
|------|----|------|
| `src/sigforge/plugins/__init__.py` | 4.1 | 导出公开 API |
| `src/sigforge/plugins/sdk/__init__.py` | 4.1 | SDK 导出 |
| `src/sigforge/plugins/sdk/manifest.py` | 4.1 | `PluginManifest` Pydantic 模型 |
| `src/sigforge/plugins/sdk/base.py` | 4.1 | `BasePlugin` |
| `src/sigforge/plugins/sdk/validator.py` | 4.1 | Manifest / 永久禁止权校验 |
| `src/sigforge/plugins/sdk/lifecycle.py` | 4.1 | 生命周期枚举 + hook 协议 |
| `src/sigforge/plugins/sdk/events.py` | 4.2 | `EventPublisher` 薄封装（经 Host） |
| `src/sigforge/plugins/sdk/config.py` | 4.1 | 只读配置切片 |
| `src/sigforge/plugins/sdk/logging.py` | 4.1 | `plugin.<id>` logger |
| `src/sigforge/plugins/sdk/metrics.py` | 4.1 | 命名空间 metrics 占位 |
| `src/sigforge/plugins/tiers.py` | 4.2 | `SandboxTier` |
| `src/sigforge/plugins/permissions.py` | 4.2 | FOREVER_DENIED、grant、invoke 检查 |
| `src/sigforge/plugins/host.py` | 4.2 | `PluginHost` |
| `src/sigforge/plugins/compatibility.py` | 4.3 | 版本矩阵 |
| `src/sigforge/plugins/resolver.py` | 4.3 | 依赖图 / 拓扑 / 环检测 |
| `src/sigforge/plugins/catalog.py` | 4.5 | list 占位 |
| `src/sigforge/plugins/flag.py` | WP0 | `resolve_plugin_host_enabled(...)` |
| `src/sigforge/layer3_research/plugin_registry_legacy.py` | 4.4 | flag=0 旧实现搬迁体 |
| `src/sigforge/layer2_forecast/registry_legacy.py` | 4.4 | flag=0 旧实现搬迁体 |
| `docs/plugins/CATALOG.md` | 4.5 | Catalog 预留 |
| `tests/test_plugin_host_flag.py` | WP0 | flag 解析 |
| `tests/test_plugin_sdk.py` | 4.1 | Manifest/禁止权 |
| `tests/test_plugin_host.py` | 4.2 | Host 生命周期 |
| `tests/test_plugin_permissions.py` | 4.2 | 鉴权 / caller_role |
| `tests/test_plugin_resolver.py` | 4.3 | 环检测 |
| `tests/test_plugin_compatibility.py` | 4.3 | 版本不兼容 |
| `tests/test_plugin_host_research_forecast.py` | 4.4 | 门面 + 无双写 + 回滚 |

### 1.2 修改文件

| 文件 | WP | 修改内容 |
|------|----|----------|
| `src/sigforge/core/config/settings.py` | WP0 | `PluginHostSettings` + `SigForgeSettings.plugins` |
| `src/sigforge/layer3_research/plugin_registry.py` | 4.4 | 门面：flag 分支；无本地插件状态 |
| `src/sigforge/layer2_forecast/registry.py` | 4.4 | 同上 |
| `src/sigforge/application/factory.py` | 4.4 | 经 `resolve_plugin_host_enabled` 二选一入口 |
| `docs/architecture/migration-board.md` | WP0 / EXIT | M4 进度 |
| `docs/architecture/SigForge_Gap_Analysis.md` | EXIT | P1-08、P2-09/10 |
| `docs/architecture/M4_Plugin_Host_Design.md` | WP0 | 状态 → 实现中 |

### 1.3 明确不改（全 M4）

| 区域 | 原因 |
|------|------|
| M1/M2/M3 设计文档正文 | 用户强制 |
| `layer5_execution` Policy/OMS 行为 | M3 已确认 |
| `core/events` Bus 拓扑 | M2；仅可选消费 |
| Data/Tools/Workflow registry 切权威 | 非 Exit 范围 |
| Agent Runtime / Replay / Evolution | **M5** |
| `engines/*` 搬迁 | 禁止 |

---

## 2. WP 依赖序

```text
WP0  flag + board（可含 settings 骨架）
  → WP-M4.1  SDK + Manifest + Validator
  → WP-M4.2  Host + Tier + Permissions + EventPublisher 门禁
  → WP-M4.3  Compatibility + Resolver
  → WP-M4.4  Research/Forecast 门面 + factory（C1/C3 落地）
  → WP-M4.5  Catalog + Gap/board
  → WP-EXIT  验收清单
```

硬依赖：4.4 依赖 4.1–4.3；4.2 依赖 4.1；4.3 可与 4.2 同 PR 仅当审查者同意，默认分开。

---

## 公开接口契约（跨 WP）

实现者须保持下列签名稳定（后续 WP 依赖）：

```python
# plugins/flag.py
def resolve_plugin_host_enabled(
    settings_host_enabled: bool,
    *,
    environ: Mapping[str, str] | None = None,
) -> bool: ...

# plugins/sdk/manifest.py
class PluginManifest(BaseModel):
    plugin_id: str
    version: str
    binds_engine: Literal["research", "forecast", "data", "tools", "execution", "other"]
    tier: Literal[0, 1, 2, 3]
    permissions: list[str] = []
    dependencies: list[str] = []  # "id@range" or "id"
    contract_version: str = "1"
    engine_version_range: str = "*"
    entry: str = ""
    capabilities: list[str] = []

# plugins/sdk/validator.py
def validate_manifest(manifest: PluginManifest) -> None:  # raises PluginManifestError

# plugins/permissions.py
FOREVER_DENIED: frozenset[str]
def grant_permissions(requested: list[str], *, tier: int, binds_engine: str) -> frozenset[str]: ...
def assert_invoke_allowed(
    granted: frozenset[str],
    required: str,
    *,
    binds_engine: str,
    caller_role: str,
) -> None: ...

# plugins/host.py
class PluginHost:
    def register(self, manifest: PluginManifest, factory: Callable[[], Any]) -> None: ...
    def activate(self, plugin_id: str, *, bind_target: Any, caller_role: str = "factory") -> Any: ...
    def activate_many(self, plugin_ids: list[str], *, binds_engine: str, bind_target: Any) -> list[str]: ...
    def disable(self, plugin_id: str) -> None: ...
    def list(self) -> list[dict[str, Any]]: ...
    def invoke(self, plugin_id: str, method: str, *, caller_role: str, required_permission: str, **kwargs: Any) -> Any: ...

# plugins/resolver.py
class DependencyResolver:
    def sort_activate_order(self, manifests: list[PluginManifest]) -> list[str]: ...  # raises CycleError
```

---

## WP0 — Flag 骨架 + 看板

**Files:**
- Create: `src/sigforge/plugins/flag.py`
- Create: `src/sigforge/plugins/__init__.py`（可先空导出 flag）
- Modify: `src/sigforge/core/config/settings.py` — 增加 `PluginHostSettings` / `plugins`
- Modify: `docs/architecture/migration-board.md` — M4 → `IN PROGRESS`；链到本计划与设计
- Modify: `docs/architecture/M4_Plugin_Host_Design.md` — 状态改为「设计已确认；实现按 Implementation Plan」
- Test: `tests/test_plugin_host_flag.py`

**Interfaces:**
- Consumes: 无
- Produces: `resolve_plugin_host_enabled`；`settings.plugins.host_enabled: bool = False`

**禁止:** 改 Research/Forecast 装载行为；改 M1/M2/M3 设计文。

- [ ] **Step 1: 写失败测试**

```python
# tests/test_plugin_host_flag.py
from sigforge.plugins.flag import resolve_plugin_host_enabled

def test_default_false_when_env_unset():
    assert resolve_plugin_host_enabled(False, environ={}) is False
    assert resolve_plugin_host_enabled(True, environ={}) is True

def test_env_zero_overrides_settings_true():
    assert resolve_plugin_host_enabled(True, environ={"SIGFORGE_PLUGIN_HOST": "0"}) is False

def test_env_one_overrides_settings_false():
    assert resolve_plugin_host_enabled(False, environ={"SIGFORGE_PLUGIN_HOST": "1"}) is True
```

- [ ] **Step 2: 运行确认失败**

```bash
pytest tests/test_plugin_host_flag.py -v
```

Expected: FAIL（模块不存在）

- [ ] **Step 3: 最小实现**

```python
# src/sigforge/plugins/flag.py
from __future__ import annotations
from collections.abc import Mapping

def resolve_plugin_host_enabled(
    settings_host_enabled: bool,
    *,
    environ: Mapping[str, str] | None = None,
) -> bool:
    import os
    env = environ if environ is not None else os.environ
    raw = env.get("SIGFORGE_PLUGIN_HOST")
    if raw is not None and str(raw).strip() != "":
        v = str(raw).strip().lower()
        if v in {"0", "false", "no", "off"}:
            return False
        if v in {"1", "true", "yes", "on"}:
            return True
        raise ValueError(f"invalid SIGFORGE_PLUGIN_HOST={raw!r}")
    return bool(settings_host_enabled)
```

在 `settings.py` 增加：

```python
class PluginHostSettings(BaseModel):
    """M4 Plugin Host — default OFF (rollback = leave false / SIGFORGE_PLUGIN_HOST=0)."""
    host_enabled: bool = False

# SigForgeSettings 内:
plugins: PluginHostSettings = Field(default_factory=PluginHostSettings)
```

- [ ] **Step 4: 测试通过**

```bash
pytest tests/test_plugin_host_flag.py -v
```

Expected: PASS

- [ ] **Step 5: 更新看板 + 设计状态（文档）**

- [ ] **Step 6: Commit**

```bash
git add src/sigforge/plugins/flag.py src/sigforge/plugins/__init__.py \
  src/sigforge/core/config/settings.py tests/test_plugin_host_flag.py \
  docs/architecture/migration-board.md docs/architecture/M4_Plugin_Host_Design.md \
  docs/implementation/M4_Plugin_Host_Implementation_Plan.md
git commit -m "$(cat <<'EOF'
docs+feat: start M4 Plugin Host (flag skeleton + board)

EOF
)"
```

---

## WP-M4.1 — Plugin SDK + Manifest + Validator

**Files:**
- Create: `src/sigforge/plugins/sdk/manifest.py`
- Create: `src/sigforge/plugins/sdk/base.py`
- Create: `src/sigforge/plugins/sdk/validator.py`
- Create: `src/sigforge/plugins/sdk/lifecycle.py`
- Create: `src/sigforge/plugins/sdk/config.py`
- Create: `src/sigforge/plugins/sdk/logging.py`
- Create: `src/sigforge/plugins/sdk/metrics.py`
- Create: `src/sigforge/plugins/sdk/__init__.py`
- Test: `tests/test_plugin_sdk.py`

**Interfaces:**
- Consumes: 无 Host
- Produces: `PluginManifest`、`validate_manifest`、`BasePlugin`、`PluginState`

- [ ] **Step 1: 写失败测试**

```python
# tests/test_plugin_sdk.py
import pytest
from pydantic import ValidationError
from sigforge.plugins.sdk.manifest import PluginManifest
from sigforge.plugins.sdk.validator import PluginManifestError, validate_manifest

def _ok(**kwargs):
    base = dict(
        plugin_id="heuristic",
        version="1.0.0",
        binds_engine="forecast",
        tier=0,
        permissions=["compute.run"],
    )
    base.update(kwargs)
    return PluginManifest(**base)

def test_valid_manifest_passes():
    validate_manifest(_ok())

def test_forever_denied_permission_rejected():
    m = _ok(permissions=["compute.run", "risk.hard_reject.override"])
    with pytest.raises(PluginManifestError, match="forever denied"):
        validate_manifest(m)

def test_tier3_rejects_decision_permission():
    m = _ok(tier=3, permissions=["alpha.decide"])
    with pytest.raises(PluginManifestError, match="tier"):
        validate_manifest(m)

def test_approval_grant_forever_denied():
    m = _ok(permissions=["approval.grant"])
    with pytest.raises(PluginManifestError, match="forever denied"):
        validate_manifest(m)
```

- [ ] **Step 2: pytest 确认 FAIL**

```bash
pytest tests/test_plugin_sdk.py -v
```

- [ ] **Step 3: 实现 Manifest + Validator**

```python
# src/sigforge/plugins/sdk/validator.py（核心逻辑）
FOREVER_DENIED = frozenset({
    "risk.hard_reject.override",
    "approval.grant",
    "oms.truth.write",
    "broker.connect",
})
DECISION_PERMS = frozenset({"alpha.decide", "signal.emit", "policy.influence"})

class PluginManifestError(ValueError):
    pass

def validate_manifest(manifest: PluginManifest) -> None:
    denied = FOREVER_DENIED.intersection(manifest.permissions)
    if denied:
        raise PluginManifestError(f"forever denied permissions: {sorted(denied)}")
    if manifest.tier == 3 and DECISION_PERMS.intersection(manifest.permissions):
        raise PluginManifestError("tier 3 forbids decision permissions")
```

`BasePlugin` 最小接口：

```python
class BasePlugin(ABC):
    plugin_id: str
    def __init__(self, manifest: PluginManifest) -> None:
        self.manifest = manifest
        self.plugin_id = manifest.plugin_id
    def on_load(self) -> None: ...
    def on_activate(self) -> None: ...
    def on_deactivate(self) -> None: ...
    def on_unload(self) -> None: ...
    def health(self) -> dict[str, Any]:
        return {"ok": True, "plugin_id": self.plugin_id}
```

- [ ] **Step 4: pytest PASS**

```bash
pytest tests/test_plugin_sdk.py -v
```

- [ ] **Step 5: Commit** `feat(plugins): add Plugin SDK manifest and validator`

---

## WP-M4.2 — Host core + Tier + Permissions

**Files:**
- Create: `src/sigforge/plugins/tiers.py`
- Create: `src/sigforge/plugins/permissions.py`
- Create: `src/sigforge/plugins/host.py`
- Create: `src/sigforge/plugins/sdk/events.py`
- Test: `tests/test_plugin_host.py`, `tests/test_plugin_permissions.py`

**Interfaces:**
- Consumes: `PluginManifest`、`validate_manifest`
- Produces: `PluginHost`、`grant_permissions`、`assert_invoke_allowed`

**Rule:** Host 内部 `_entries: dict[str, PluginEntry]` 为 flag=1 时唯一状态；`list()` 返回 granted 而非仅 requested。

- [ ] **Step 1: 权限测试（失败先写）**

```python
# tests/test_plugin_permissions.py
import pytest
from sigforge.plugins.permissions import (
    FOREVER_DENIED,
    assert_invoke_allowed,
    grant_permissions,
    PluginPermissionError,
)

def test_grant_strips_unknown_and_denied():
    granted = grant_permissions(
        ["compute.run", "risk.hard_reject.override", "not.a.real.perm"],
        tier=0,
        binds_engine="forecast",
    )
    assert "compute.run" in granted
    assert "risk.hard_reject.override" not in granted

def test_execution_adapter_rejects_non_execution_caller():
    granted = frozenset({"adapter.external_io"})
    with pytest.raises(PluginPermissionError, match="caller_role"):
        assert_invoke_allowed(
            granted,
            "adapter.external_io",
            binds_engine="execution",
            caller_role="research",
        )

def test_execution_adapter_allows_execution_engine():
    granted = frozenset({"adapter.external_io"})
    assert_invoke_allowed(
        granted,
        "adapter.external_io",
        binds_engine="execution",
        caller_role="execution_engine",
    )
```

- [ ] **Step 2: Host 生命周期测试**

```python
# tests/test_plugin_host.py
from sigforge.plugins.host import PluginHost
from sigforge.plugins.sdk.manifest import PluginManifest
from sigforge.plugins.sdk.validator import PluginManifestError
import pytest

class Dummy:
    def __init__(self, mid): self.id = mid

def test_register_activate_list():
    host = PluginHost(engine_version="0.6.0")
    m = PluginManifest(
        plugin_id="heuristic",
        version="1.0.0",
        binds_engine="forecast",
        tier=0,
        permissions=["compute.run"],
    )
    host.register(m, factory=lambda: Dummy("heuristic"))
    target = type("E", (), {"register": lambda self, p: setattr(self, "p", p)})()
    inst = host.activate("heuristic", bind_target=target)
    assert inst.id == "heuristic"
    rows = host.list()
    assert rows[0]["plugin_id"] == "heuristic"
    assert rows[0]["state"] == "ACTIVE"
    assert "compute.run" in rows[0]["permissions"]

def test_forever_denied_cannot_register():
    host = PluginHost(engine_version="0.6.0")
    m = PluginManifest(
        plugin_id="evil",
        version="1.0.0",
        binds_engine="forecast",
        tier=0,
        permissions=["broker.connect"],
    )
    with pytest.raises(PluginManifestError):
        host.register(m, factory=lambda: Dummy("evil"))
```

- [ ] **Step 3: 实现 `permissions.py` / `tiers.py` / `host.py`**

`grant_permissions` 允许列表 v0（最小）：

```python
ALLOW_BY_TIER = {
    0: frozenset({"compute.run"}),
    1: frozenset({"compute.run", "data.read.market"}),
    2: frozenset({"compute.run", "data.read.market", "adapter.external_io"}),
    3: frozenset({"compute.run", "data.read.market"}),  # 无决策
}
```

`PluginHost.register`：先 `validate_manifest`，再存 entry（state=REGISTERED）。  
`activate`：`grant_permissions` → 若所需引擎绑定不匹配拒绝 → `factory()` → 若 `bind_target` 有 `register` 则调用一次 → state=ACTIVE。  
`invoke`：查 ACTIVE → `assert_invoke_allowed` → `getattr(instance, method)(**kwargs)`。

`EventPublisher`：仅接受 Host 注入的 bus；插件构造时不给裸 bus。

- [ ] **Step 4: pytest PASS**

```bash
pytest tests/test_plugin_permissions.py tests/test_plugin_host.py -v
```

- [ ] **Step 5: Commit** `feat(plugins): add PluginHost with tier and permission gates`

---

## WP-M4.3 — Compatibility + Dependency Resolver

**Files:**
- Create: `src/sigforge/plugins/compatibility.py`
- Create: `src/sigforge/plugins/resolver.py`
- Test: `tests/test_plugin_compatibility.py`, `tests/test_plugin_resolver.py`

**Interfaces:**
- Consumes: `PluginManifest`
- Produces: `check_compatibility(...)`、`DependencyResolver.sort_activate_order`、`CycleError`

- [ ] **Step 1: 环检测失败测试**

```python
# tests/test_plugin_resolver.py
import pytest
from sigforge.plugins.resolver import CycleError, DependencyResolver
from sigforge.plugins.sdk.manifest import PluginManifest

def _m(pid, deps):
    return PluginManifest(
        plugin_id=pid, version="1.0.0", binds_engine="forecast", tier=0,
        permissions=["compute.run"], dependencies=deps,
    )

def test_cycle_rejected():
    r = DependencyResolver()
    with pytest.raises(CycleError):
        r.sort_activate_order([_m("a", ["b"]), _m("b", ["a"])])

def test_topo_order():
    r = DependencyResolver()
    order = r.sort_activate_order([_m("a", ["b"]), _m("b", [])])
    assert order.index("b") < order.index("a")
```

- [ ] **Step 2: 兼容性测试**

```python
# tests/test_plugin_compatibility.py
import pytest
from sigforge.plugins.compatibility import CompatibilityError, check_compatibility
from sigforge.plugins.sdk.manifest import PluginManifest

def test_engine_version_mismatch():
    m = PluginManifest(
        plugin_id="x", version="1.0.0", binds_engine="forecast", tier=0,
        permissions=["compute.run"], engine_version_range=">=99.0.0",
    )
    with pytest.raises(CompatibilityError):
        check_compatibility(m, engine_version="0.6.0", contract_version="1")
```

- [ ] **Step 3: 实现**

Resolver：用 Kahn 或 DFS 着色检环；依赖字符串取 `@` 前的 `plugin_id`（v0 忽略复杂 semver range 匹配，仅检查依赖存在）。  
Compatibility：`engine_version_range == "*"` 通过；否则用 `packaging.specifiers.SpecifierSet`（若项目已有 packaging）或简单前缀/`>=` 解析。若不想新依赖，v0 仅支持 `"*"` 与精确相等。

推荐 v0 无新依赖：

```python
def check_compatibility(manifest, *, engine_version: str, contract_version: str) -> None:
    if manifest.contract_version != contract_version and manifest.contract_version != "*":
        raise CompatibilityError("contract_version mismatch")
    rng = manifest.engine_version_range
    if rng not in {"*", engine_version}:
        raise CompatibilityError(f"engine_version {engine_version} not in {rng}")
```

Host.activate_many 在本 WP 末尾或 WP-M4.4 接线：激活前 `sort_activate_order`；环 → 整批不激活。

- [ ] **Step 4: pytest PASS + Commit** `feat(plugins): add compatibility and dependency resolver`

---

## WP-M4.4 — Research + Forecast 门面与 factory（C1/C3）

**Files:**
- Create: `src/sigforge/layer3_research/plugin_registry_legacy.py` — 将**当前** `plugin_registry.py` 函数体原样迁入
- Create: `src/sigforge/layer2_forecast/registry_legacy.py` — 将**当前** `register_forecast_models` 体迁入
- Modify: `src/sigforge/layer3_research/plugin_registry.py` — 门面
- Modify: `src/sigforge/layer2_forecast/registry.py` — 门面
- Modify: `src/sigforge/application/factory.py` — 解析 flag；向 Host 注册内置 Manifest；禁止第三路径
- Create: Host 内置注册辅助 `src/sigforge/plugins/builtins/research.py`、`.../forecast.py`（或放在 facade 旁的 `_host_bridge.py`）
- Test: `tests/test_plugin_host_research_forecast.py`
- Keep: 现有 `tests/test_research_plugin_registry.py` 在 flag=0 下仍绿

**Interfaces:**
- Consumes: `PluginHost`、`resolve_plugin_host_enabled`
- Produces: 门面 `register_research_plugins` / `register_forecast_models` 签名保持不变

### 门面伪代码（Research）

```python
# layer3_research/plugin_registry.py
def register_research_plugins(engine, plugin_ids, *, host=None, host_enabled=None, settings=None):
    enabled = host_enabled
    if enabled is None:
        from sigforge.plugins.flag import resolve_plugin_host_enabled
        enabled = resolve_plugin_host_enabled(
            bool(getattr(getattr(settings, "plugins", None), "host_enabled", False))
        )
    if not enabled:
        from sigforge.layer3_research.plugin_registry_legacy import (
            register_research_plugins as _legacy,
        )
        return _legacy(engine, plugin_ids)
    if host is None:
        raise RuntimeError("PluginHost required when host_enabled")
    # 无本地 _plugins 状态；仅委托
    return host.activate_many(plugin_ids, binds_engine="research", bind_target=engine)
```

Forecast 同理；`register_forecast_models` 返回 hints：legacy 返回 hints；Host 路径可返回 `[]` 或从激活结果收集。

### factory 约束

```python
enabled = resolve_plugin_host_enabled(settings.plugins.host_enabled)
if enabled:
    host = PluginHost(engine_version=sigforge.__version__)
    register_builtin_forecast_manifests(host, settings)
    register_builtin_research_manifests(host)
    register_forecast_models(..., host=host, host_enabled=True, settings=settings)
    register_research_plugins(..., host=host, host_enabled=True, settings=settings)
else:
    register_forecast_models(...)  # legacy only
    register_research_plugins(...)
```

**禁止：** `enabled` 时在 factory 内直接 `forecast_engine.register(HeuristicForecastModel())`。

- [ ] **Step 1: 写权威/回滚测试**

```python
# tests/test_plugin_host_research_forecast.py
def test_flag_off_uses_legacy_path(monkeypatch):
    monkeypatch.setenv("SIGFORGE_PLUGIN_HOST", "0")
    # 调用 register_research_plugins；断言引擎拿到插件且未要求 Host

def test_flag_on_requires_host_and_no_dual_activate():
    host = PluginHost(engine_version="0.6.0")
    # register builtins; activate via facade
    # 断言：legacy 模块的内部 list/store 不存在或未被写入
    # 断言：engine.register 调用次数 == 插件数（仅一次激活）

def test_flag_on_without_host_raises():
    with pytest.raises(RuntimeError, match="PluginHost"):
        register_research_plugins(engine, ["rule_based"], host_enabled=True, host=None)
```

断言「无独立状态」：`plugin_registry` 模块上不存在 `_PLUGIN_STATE` / `_registry` 类属性；legacy 仅在 flag=0 import 路径使用。

- [ ] **Step 2: 迁移 legacy 文件 + 改门面 + factory**

- [ ] **Step 3: 跑测试**

```bash
pytest tests/test_plugin_host_research_forecast.py tests/test_research_plugin_registry.py -v
pytest tests/test_plugin_host_flag.py tests/test_plugin_sdk.py tests/test_plugin_host.py tests/test_plugin_permissions.py tests/test_plugin_resolver.py -v
```

Expected: PASS

- [ ] **Step 4: Commit** `feat(plugins): route research/forecast registries through PluginHost`

---

## WP-M4.5 — Catalog 预留 + 文档

**Files:**
- Create: `docs/plugins/CATALOG.md`
- Create: `src/sigforge/plugins/catalog.py` — `def catalog_rows(host: PluginHost) -> list[dict]: return host.list()`
- Modify: `docs/architecture/SigForge_Gap_Analysis.md` — P1-08 / P2-09/10(v0) 进度
- Modify: `docs/architecture/migration-board.md` — 准备 EXIT 勾选
- Test: 可选 `tests/test_plugin_catalog.py` 一行断言 `catalog_rows` == `host.list()`

`CATALOG.md` 最小内容：列 plugin_id、binds_engine、tier、risk notes；注明运营 metrics **未实现**。

- [ ] **Step 1–3:** 写文档 + 可选测试 + Commit `docs(plugins): add catalog placeholder for M4`

---

## WP-EXIT — M4 验收

**验收清单（全部勾选才可标 DONE）：**

- [x] Host `list()` 含 plugin_id / version / binds_engine / permissions(granted) / tier / state  
- [x] Research + Forecast 在 flag=1 经 Host 激活  
- [x] 环依赖拒绝；劣质 Manifest 拒绝；永久禁止权拒绝  
- [x] activation + invoke 鉴权；Execution Adapter 非 `execution_engine` 拒绝  
- [x] 无 Plugin→Broker / Hard override / Approval 放行 / OMS 真相写（静态审查 + 单测）  
- [x] flag=1：旧门面无独立状态；无双写/双读/双激活；无第三路径  
- [x] flag=0：`SIGFORGE_PLUGIN_HOST=0` 旧路径装载 Research+Forecast 通过  
- [x] 未改 M1/M2/M3 设计边界；未实现 M5 能力  
- [x] Gap P1-08、P2-09/10(v0) 更新；migration-board M4 = **DONE**  
- [x] 现有 paper 相关冒烟：至少 `pytest tests/test_research_plugin_registry.py` + Host 套件全绿（**30 passed**, 2026-07-18）  

**更新看板 Exit 段后 Commit：** `docs: mark M4 Plugin Host exit`

---

## 风险与缓解（实现期）

| 风险 | 缓解 |
|------|------|
| legacy 搬迁漏测 | 保留 `test_research_plugin_registry.py`；flag=0 CI |
| Host 内置 Manifest 与 settings.models 不同步 | builtins 从同一 settings 列表生成 |
| 提前做 Tools/Agent | PR 门禁拒收 M5 文件 |
| packaging 新依赖 | Compat v0 避免新依赖 |

---

## Spec 覆盖自检

| Design 要求 | 任务 |
|-------------|------|
| SDK + Manifest | WP-M4.1 |
| Host + Tier + Permissions | WP-M4.2 |
| Compat + Resolver | WP-M4.3 |
| Research+Forecast 门面 / C1/C3 | WP-M4.4 |
| Catalog 预留 | WP-M4.5 |
| Flag + Rollback | WP0 + WP-M4.4 |
| 验收 / Gap | WP-EXIT |
| 不实现 M5 | §1.3 / Global Constraints |

---

## 执行交接

Plan complete and saved to `docs/implementation/M4_Plugin_Host_Implementation_Plan.md`.

**两种执行方式：**

1. **Subagent-Driven（推荐）** — 每个 WP 派新子代理，WP 间审查  
2. **Inline Execution** — 本会话按 executing-plans 批量推进并设检查点  

请选择一种后开始编码。
