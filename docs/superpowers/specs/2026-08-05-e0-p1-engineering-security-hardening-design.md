# E0/P1 Engineering Foundation & Security Hardening — Design Spec

**日期:** 2026-08-05
**状态:** 待用户审阅（Design 已获批准进入写入阶段）
**工作流:** Superpowers brainstorming → design spec → writing-plans → 实施
**输入:**
- `Independent Project Completion Audit`（2026-08-05）
- `Master Completion Roadmap v2`（2026-08-05）
- Brainstorming 设计（E0/P1，Option B，3 项设计决策采用推荐默认值）

---

## 1. 背景与目标

SigForge 尚未完成（Engineering/Research/Trading/Production/Alpha 均未达 Gate）。
本阶段只关闭 Roadmap v2 中的 **E0 Repository Foundation** 与 **P1 Security Hardening**
两项 Gate 的阻塞项，不新增能力，不改变任何业务语义。

目标不是“把安全问题修一下”，而是让 E0/P1 获得**可审计、可复现、可验证的 Exit Evidence**：

```text
E0 Exit: Repository Foundation = PASS / FAIL
P1 Exit: Security Hardening   = PASS / FAIL
```

每个 PASS 必须四件套齐全：Implementation + Automated Test + CI Evidence + Runtime/Repository Evidence。
不允许“代码存在 = Gate PASS”。

## 2. 基线（已实测）

| 检查项 | 实测结果 |
|---|---|
| Git | HEAD `c1d94d3`，`master` ahead 1，working tree clean |
| `.venv312/` | 仍被跟踪（450 文件，首次进入 `58c86ab`）；`.gitignore` 已含 `.venv312/` |
| API 鉴权 | `install_api_auth` 在 `SIGFORGE_API_KEY` 为空时不安装中间件 → 默认全开放 |
| API 测试 | `tests/test_api.py`、`test_api_routes.py` 均按无鉴权编写 |
| freqtrade 凭据 | 3 个 JSON 配置含 `password: freqtrade` 与 `jwt_secret_key: somethingRandomSomethingRandom123`；`api_server.enabled=false`（休眠） |
| CI | 仅 `.github/workflows/ci.yml`；无 secrets scanning；无 coverage；注释含 mojibake（`鈥?`） |
| Secrets | `.env` 未跟踪；已跟踪配置仅空占位/env 引用；`sf admin doctor --secrets` 已存在 |
| Dependency | `pip-audit`/`bandit`/`gitleaks`/`pre-commit` 均未安装；无 lock 文件 |
| Coverage | `pytest-cov`/`coverage` 未安装；本地与 CI 均未测过基线 |
| `model_performance` | 0 行（本阶段不动，属 E1） |

## 3. 范围 / 非目标

**In scope:**

- `.venv312/` 移出 Git index（不重写历史）
- API 默认拒绝未鉴权请求（仅改 `api/auth.py` 语义 + 相关测试）
- freqtrade 默认凭据 → 环境变量配置化
- secrets scanning 入 CI（gitleaks）
- dependency audit 可执行（pip-audit + `security` dev extra + CI job）
- coverage 工具加入 + 基线测量并冻结阈值
- CI mojibake 修复；`.env.example` 注释更新；`.gitignore` 补 coverage 产物
- 新增 `tests/test_repo_hygiene.py` 与 `tests/test_api_auth.py`

**Out of scope（禁止顺手做）：**

- `model_performance` 写入（E1）
- StrategyPort / Portfolio Alpha Binding / Bandit / RL
- Alpha validation / claim / OOS / Phase 13 语义（零改动）
- 新数据源 / 新模型 / 新 Dashboard
- 分支保护、MR 模板、CODEOWNERS、release workflow（P3）
- lock 文件 / 依赖锁定（P3）
- `.venv312` 历史重写、本地 refs 清理、任何远程变更
- 任何 trading activity / live 行为

## 4. 方案

采用 **Option B — Gate-Oriented Hardening**：

- Option A（最小修复）：仅关 blocker，每个 PASS 缺独立自动化证据。否决。
- **Option B（推荐）**：每个 Exit Criterion 绑定实现 + 自动化测试 + CI 证据 + 运行时证据。采用。
- Option C（Security + CI Foundation）：范围蔓延到 P3。本阶段否决，留待后续 Gate。

原则：所有新测试 isolated + tmp + 无 canonical DB + 无网络交易；业务语义零改动。

## 5. 设计决策（采用推荐默认值，可在用户审阅时修订）

1. **API deny 语义**：无 key 时仍安装中间件，非公开路径一律 401（服务可启动，显式可测）；不做启动 fail-fast。
2. **Coverage 阈值**：CI 干净环境首跑测基线，冻结为 `pyproject.toml` 的 `[tool.coverage.report] fail_under`。
3. **gitleaks 范围**：gitleaks-action 只扫 PR/push 的新 commit（避免历史 `.venv312` 误报阻塞）；全历史扫描仅文档化建议，不进 Gate。

## 6. 组件设计

### D1 — `.venv312/` 移出 index

- 实现：`git rm -r --cached .venv312`（index-only；磁盘保留；`.gitignore` 已覆盖）
- 测试：`test_repo_hygiene` 断言 `git ls-files` 无 `.venv312/` 路径且 `.gitignore` 含 `.venv312/`
- 证据：本地 `git ls-files .venv312` 为空；CI 中该测试绿

### D2 — API 默认拒绝未鉴权

- 实现：修改 `sigforge/api/auth.py`：
  - `install_api_auth(app, api_key=None, require_auth=True)`：key 为空时也安装 `APIKeyMiddleware`（空 key）
  - 中间件逻辑：`_PUBLIC_PREFIXES` 保持公开；其余路径在无 key 或 key 不匹配时返回 401
  - `create_app` 增加 `api_key` 参数，便于测试注入；`/trade`、`/analyze`、`/positions` 等默认匿名不可达
- 测试：新增 `tests/test_api_auth.py`：无 key → `/analyze`、`/trade` 401；正确 key → 200；错误 key → 401；`/health`、`/metrics` 公开
- 更新：`tests/test_api.py`、`test_api_routes.py` 注入 key 后保持原有 200 断言（业务语义不变）
- 失败语义：`{"detail": "Unauthorized"}`，HTTP 401

### D3 — Secrets scanning 入 CI

- 实现：`.github/workflows/ci.yml` 增加 gitleaks job（`gitleaks/gitleaks-action@v2`，PR + push）；仓库根新增 `.gitleaks.toml`（allowlist 仅收敛测试 fixture/占位符；旧默认凭据字符串不放 allowlist，直接移除）
- 测试：hygiene 测试断言旧默认凭据字符串已从跟踪文件消失
- 证据：CI gitleaks job 绿；本地 `gitleaks detect --source . --no-git` 无命中（文档化）

### D4 — freqtrade 默认凭据配置化

- 实现：`freqtrade/user_data/config/sigforge_live.json`、`sigforge_testnet.json`、`sigforge_testnet.docker.json` 中 `api_server.password` 与 `jwt_secret_key` 改为 `${FREQTRADE_API_PASSWORD}` / `${FREQTRADE_JWT_SECRET_KEY}`（freqtrade 原生 env 展开；`api_server.enabled=false`，无运行时影响）
- 文档：`docs/freqtrade/setup.md` 注明所需环境变量
- 测试：hygiene 测试断言 `somethingRandomSomethingRandom123` 与 `"password": "freqtrade"` 零命中
- 证据：`git grep` 零命中 + 测试绿

### D5 — Dependency audit 可执行

- 实现：`pyproject.toml` 增加 `[project.optional-dependencies] security = ["pip-audit>=2.8"]`；CI 增加 audit job：安装 `.[dev,security]` 后运行 `pip-audit`
- 测试：CI job 本身为证据（依赖网络，不做本地单测）
- 文档：README/scripts 记录本地命令 `pip install -e ".[security]" && pip-audit`

### D6 — Coverage 基线

- 实现：dev extra 增加 `pytest-cov`；`pyproject.toml` 增加 `[tool.coverage.report] fail_under = <baseline>`；CI test job 使用 `--cov=sigforge --cov-report=term-missing`（阈值由配置文件生效，不依赖 CLI 参数）
- 基线测定：CI 干净环境首跑得到实测覆盖率后，将数值写入 `fail_under` 并提交（`<baseline>` 不是待定值，而是“首跑实测值”的占位）
- 安全说明：CI 为 fresh checkout（无 `data/`），不触碰 canonical DB；本地不跑全量 coverage
- 证据：CI coverage artifact + fail_under 生效

### D7 — CI 编码与文档卫生

- 修复 `ci.yml` 注释 mojibake；更新 `.env.example` 中 `SIGFORGE_API_KEY` 注释（未设置 → API 默认拒绝非公开请求）；`.gitignore` 增加 `.coverage`、`htmlcov/`、`coverage.xml`
- 测试：hygiene 测试断言 `ci.yml` 无替换符/乱码字符

### D8 — 新增测试文件

- `tests/test_repo_hygiene.py`：`.venv312/` 未跟踪、`.gitignore` 关键条目、旧默认凭据零命中、CI 文件无 mojibake
- `tests/test_api_auth.py`：鉴权矩阵（无 key / 正确 key / 错误 key / 公开路径）
- 全部使用 tmp/static_data；不触碰 canonical DB；无网络交易

## 7. Exit Criteria

### E0 — Repository Foundation

| # | Criterion | Implementation | Automated Test | CI Evidence | Runtime/Repo Evidence |
|---|---|---|---|---|---|
| E0-1 | `.venv312/` 不再被跟踪 | D1 | `test_repo_hygiene` | CI 绿 | `git ls-files .venv312` = 0 |
| E0-2 | 无默认凭据字符串 | D4 | `test_repo_hygiene` | CI 绿 | `git grep` 零命中 |
| E0-3 | API 默认拒绝未鉴权 | D2 | `test_api_auth` | CI 绿 | 无 key 请求返回 401 |
| E0-4 | CI 无 mojibake | D7 | `test_repo_hygiene` | CI 绿 | 文件 UTF-8 可读 |
| E0-5 | coverage 基线已测量并冻结 | D6 | coverage job | CI artifact | `fail_under` 生效 |

### P1 — Security Hardening

| # | Criterion | Implementation | Automated Test | CI Evidence | Runtime/Repo Evidence |
|---|---|---|---|---|---|
| P1-1 | secrets scanning 入 CI | D3 | hygiene 断言旧凭据已删 | gitleaks job 绿 | 本地 `gitleaks detect` 无命中 |
| P1-2 | dependency audit 可执行 | D5 | —（CI 证据） | audit job 绿 | 本地 `pip-audit` 可运行 |
| P1-3 | 默认凭据移除/配置化 | D4 | `test_repo_hygiene` | CI 绿 | `git grep` 零命中 |
| P1-4 | 不泄露真实 secrets | D3 | `test_api_auth` 不含真实 key | gitleaks 绿 | `.env` 仍不入库 |
| P1-5 | 安全测试存在且隔离 | D8 | 全绿 | CI 绿 | 测试仅用 tmp/static |

任一项缺证据 → 该 Gate 标 FAIL，不宣称完成。

## 8. 测试与验证策略

实施完成后执行（全部只读/隔离）：

1. `git diff --check`（无 whitespace 错误）
2. `pytest tests/test_repo_hygiene.py tests/test_api_auth.py tests/test_api.py tests/test_api_routes.py`（`-p no:cacheprovider` + 临时 `--basetemp`）
3. 回归抽样：沿用上次 79 个验证逻辑测试（tmp 目录）
4. `git ls-files .venv312` 必须为空
5. `git grep -n 'somethingRandom\|"password": "freqtrade"'` 必须零命中
6. CI 配置有效性：YAML 解析 + gitleaks/pip-audit/coverage job 在 CI 验证
7. 确认实现过程未触碰 canonical DB / runtime state / Phase13
8. 产出 E0/P1 Exit Checklist（逐项勾选 + 证据路径）

## 9. 风险与回滚

| 风险 | 缓解 | 回滚 |
|---|---|---|
| API 行为变化影响本地工具 | 保留公开前缀；文档明示需设 `SIGFORGE_API_KEY` | 单文件 revert `api/auth.py` |
| gitleaks 误报（历史 `.venv312`） | 只扫新 commit；allowlist 收敛 | 移除 CI job / 调整 allowlist |
| pip-audit 网络依赖 | 独立 CI job，不阻塞主测试 | 移除 job |
| coverage 阈值过严/过松 | CI 首跑测基线后冻结，阈值可调整 | 改 `fail_under` 值 |
| freqtrade 配置改动 | `api_server.enabled=false`，无运行时影响 | revert 3 个 JSON |

## 10. 验收清单（最终）

- [ ] `git ls-files .venv312` 为空
- [ ] 无 key API 请求 401；正确 key 200；公开路径公开
- [ ] gitleaks CI job 绿
- [ ] pip-audit CI job 绿
- [ ] coverage 基线已冻结且 CI 生效
- [ ] `ci.yml` 无 mojibake
- [ ] 旧默认凭据字符串零命中
- [ ] `.env` 未入库；无真实 secret 新增
- [ ] E0/P1 Exit Checklist 四件套齐全
