# 冻结前多因子审计基线恢复与策略构建器接入核验

## 审计输入

- Git 基线为 `integrated` 的 `654305eac280f20888d7b2a0fe85d2a86b8b673c`，包含本地未提交的宿主接入改动。原有 Node 策略功能来自该提交的 TypeScript 引擎，以及 AI Studio 导出的桌面 `server.ts` 路由。桌面导出文件 SHA-256 为 `fe632b9c49546763af56af3649b0afe9b5256b3bb25ba6cdaec305e60aca434c`。
- 当前实证归档的根 SHA-256 为 `3e5a78074ab42bf39139996c9e8dde4592a1b0e0093d7f803005759b2ea7f448`。五份同名最新报告和登记表来自本机归档重建后的验收运行，归属当前探索批次。

## 历史基线恢复结果

| 查找范围 | 结果 |
|---|---|
| 当前仓库的分支、标签、远程跟踪提交、reflog 及 Git 对象 | 对五个文件名及 `pre_m4r_baseline/` 执行全历史路径查询，无命中。另从 `git fsck --no-reflogs --unreachable` 查得 31 个不可达提交，对这些提交执行同样的路径历史查询，无命中。 |
| GitHub `origin` | `git ls-remote` 返回 57 条分支、标签及标签解引用记录，以及 46 条可见 PR head 引用。其对象均可在本机解析，查询这些可见历史无命中。 |
| Worktree、本地历史目录、附件与备份 | 遍历当前工作树、两轮隔离目录、本地 `SigForge-archive`、`SigForge-V1`、`sigforge_research`、`git-offline`、项目 `artifacts`、本机 OneDrive 同步目录及 Downloads。用 `tar -tf` 核对其中六份研究与发布压缩包成员。只找到现行验收产生的五份同名报告与副本。桌面两个附件分别为治理文本和 TypeScript 服务入口。 |

待恢复目录为 `data_runs/research_factors/pre_m4r_baseline/`：

| 原始文件 | 对照范围 |
|---|---|
| `factor_study_1d.latest.json` | 冻结前 1D 因子结果与诊断 |
| `factor_study_4h.latest.json` | 冻结前 4H 因子结果与诊断 |
| `m2_fusion_study.latest.json` | 冻结前融合与消融结果 |
| `m3_portfolio_suite.latest.json` | 冻结前组合结果、现金流与执行假设 |
| `m4a_validation.latest.json` | 冻结前验证统计、试次和样本边界 |

全部标记 `BLOCKED_MISSING_ORIGINAL`。现有冻结候选快照、数值对照向量和 AI Studio 更新日志可提供原始报告存在过的引用线索，其字节内容、版本与来源仍需原始导出证明。受影响的验收是冻结前后对照和原件完整性断言，当前归档及当前回测、验证报告的可运行性由本机测试独立验证。GitHub 结论限定于可见 Git 引用；AI Studio 未导出文件、未同步云端版本与离线介质仍待所有者提供。

恢复条件为取得原始 AI Studio 项目导出、当时备份或同批次传输件。核对导出版本和生成时间，记录五份文件逐件 SHA-256、可解析性、报告 schema 与引擎版本、归档根摘要、研究批次和跨报告关联；有原签名或哈希清单时逐件比对。先在隔离目录取证，目标目录及同名文件均不存在时才原样安装。任一原件缺失或批次不一致，维持阻塞并保留测试断言。

## 遗留接口的处置

| 遗留接口 | 用途与处置 |
|---|---|
| `GET /api/strategy-builder/catalog` | 通用研究能力目录，复用 DSL 指标、周期、标的白名单与本地仓库元数据。 |
| `GET /api/strategy-builder/sessions` | 会话管理，读取已持久化草案概览。 |
| `GET /api/strategy-builder/sessions/:id` | 版本、回测、诊断回查，读取同一会话记录。 |
| `POST /api/strategy-builder/parse` | 本地确定性规则解析，建立草案及首个版本。 |
| `POST /api/strategy-builder/modify` | 本地定向规则编辑，记录实际 DSL 差异与版本。 |
| `POST /api/strategy-builder/validate` | 复用 DSL 风控、因果与成本校验，可显式保存版本。 |
| `POST /api/strategy-builder/backtest` | 仅执行已保存并验证摘要的 DSL。复用原有 Node 回测引擎、Binance 公共历史数据和实验登记；价格、资金费和高周期输入限制在现行保留样本锁之前。 |
| `POST /api/strategy-builder/diagnose` | 诊断依据是服务端持久化的运行记录及对应版本。 |
| `POST /api/strategy-builder/reproduce` | 复用原引擎，校验版本、成本模型、数据摘要和锁定边界后再回放快照。 |
| `GET /api/research/experiments` | 客户端孤立定义，无实际调用方。移除封装，实验读取继续走已有的 Python 权威实验视图和独立 Node 探索投影。 |

原桌面导出另有 `/sessions/:id/compare`，当前前端无调用，保留底层差异计算能力。旧工作台到 Python 周频规格的转写会替换规则、因子和时间窗，并丢失成本、风控和执行语义，已收口该快捷入口。Python 周频和日内表单仍各自处理策略提案及审批。大背离通过 `IntradaySpecSection`、`/api/research/intraday-specs` 和 `divergence_reversal` 研究实现完成，与此次接口处置无运行依赖。未来融合可复用的稳定边界包括版本化 DSL、校验、数据指纹、实验登记与既有组合回测接口。新的跨引擎适配须保留完整合同与审批流程。

## 验收与交接

- 在隔离工作树验证通用策略编辑和回测。公共 BTCUSDT 1H 实测使用 600 根已收盘 K 线和实际结算资金费，6 笔模拟成交，末根结束于 2026-11-30 23:59:59.999 UTC。数据指纹 `cf475ab3c382fab2e7d9ba1d98a4cea6dce6abe8028adc1c98c9465eec352efe`。新运行 `BT-MXSZJPQR` 精确复现，诊断与实验投影均由同一持久化记录读取。本次验收生成的会话和运行留在隔离目录。
- `npm run check:api`、Node 路由快照和鉴权定向测试通过。带真实归档及本机产物的 Node 套件 24 项通过、1 项因冻结前原件缺失失败。Python 前后端路由一致性、文档引用、安全态守卫与权威研究目录回归 23 项通过。
- 前端类型检查、生产构建和 386 项单测通过。浏览器通过认证入口读取了已保存的运行和版本。另一次包含大背离、路由与文档合同的 Python 回归 21 项通过。治理的冻结区与架构检查通过，最大导入强连通分量为 3，总状态因连续性链 P5_FAIL_CLOSED 仍为 PENDING。
- 交付仅同步代码与审计文档。主工作树的五份当前探索报告逐件哈希与上一轮重建副本一致。正在运行的本机进程保持原启动版本，工作台接入在代码重新载入后生效。
