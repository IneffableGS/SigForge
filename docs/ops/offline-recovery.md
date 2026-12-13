# 离线恢复与远程部署前置核验

**2026-12-13 · 基线 `integrated` / `1b76f2adca47ee98caa8424f1415bc29c29aec34` 加本轮未提交工作树。** 本地 SQLite 演练为 `CURRENTLY_VERIFIED`。远程部署为 **BLOCKED**，继续遵守 [HG-AUDIT-1025-13](deployment-security-checklist.md)。本页没有变更生产授权。

## 离线快照与恢复

[sqlite_snapshot.py](../../tools/ops/sqlite_snapshot.py) 只需要 Python 3.11+ 标准库。以仓库根目录为工作目录，以下命令使用 Linux Python 路径，Windows 对应 `.venv/Scripts/python.exe`。演练时将 `TEMP`、`TMP` 或 `TMPDIR` 指向仓库外的私有临时目录。

```sh
python3 -I -B tools/ops/sqlite_snapshot.py self-test
```

演练临时创建 4,096 行各含 1 KiB 的合成库。WAL 有已提交数据，另有尚未提交的删除，快照后再提交删除以排除从原库读取的可能。恢复到另一文件，验证总行数和有效字节。仅 `scope=SYNTHETIC_ONLY`，不产生真实研究、交易、经济或就绪证据。未接入既有 Demo 交易重启演练，不启动 SDK、服务或采集器。

允许的其他用途限已获准的**仓库外、可信、无生产权限的离线副本**。确认副本包含一致的主文件及其必要日志，目标父目录预先创建并设置私有权限。以适合该机器的非敏感路径填入以下参数。

```sh
python3 -I -B tools/ops/sqlite_snapshot.py backup "$SOURCE_COPY" "$NEW_IMAGE"
python3 -I -B tools/ops/sqlite_snapshot.py restore "$NEW_IMAGE" "$NEW_RECOVERY" --sha256 "$TRUSTED_SHA256"
```

1. `backup` 以 `mode=ro` 打开源，通过 SQLite 备份 API 复制已提交页面。读取活动 WAL 时不能采用忽略日志的 immutable 源。SQLite 可能需要管理共享内存文件，不能在零写入审计、生产目录或原始证据目录执行。每 256 页检查 60 秒复制期限，锁冲突有界重试，期限不覆盖后续完整性检查和文件系统等待。
2. 在目的地同卷的私有临时目录中校验单文件快照。执行 integrity_check 和 foreign_key_check，缺扩展、约束不满足、残留日志或文件系统不支持硬链接均应停下核查。校验通过后以不覆盖目标的硬链接发布，POSIX 环境同时同步目标目录。恢复前后均需确保目标没有其他访问者。异常退出时若目录同步失败，已发布文件也可能存在，先隔离核验，禁止自动覆盖重试。
3. `backup` 输出的 SHA-256、字节数、页数与源身份、时间、代码版本、数据库所有者一起**单独**保管。哈希不能证明来源经过授权。恢复时先复制待恢复文件，按独立来源的摘要验证副本，再检查完整性。新路径必须不存在，也不能有遗留 WAL、SHM 或回滚日志。命令成功退出码 0，失败退出码 1，参数错误为 2。
4. 还原成功后由数据所有者另核时间覆盖、业务约束、研究账本和同一版工件。任何冲突保持停用，旧副本不动。该工具不保证多库一致性、真账核对、备份加密、异域冗余或 RPO/RTO。执行域的换主、恢复交易、补偿未决订单和历史证据维护均须独立审批。

## Linux 资源隔离验收

[一次性 systemd 单元](../../deploy/systemd/sigforge-offline-recovery.service) 只执行带 `--require-sandbox` 的合成自测。采用临时用户、私有临时空间、网络隔离、只读系统、空能力集，CPU 配额一核，软内存限 192 MiB、硬限 256 MiB、任务上限 16、90 秒超时。无定时器、自动重启或安装段。隔离镜像仅需将该工具放在单元声明的路径并预装 `/usr/bin/python3`，不应挂载仓库内的配置、数据或凭据。

真正 Linux 验收时先在隔离镜像校验单元语法，然后在获准的本地实验机以该单元运行一次。进程读自身的 uid、NoNewPrivs、有效 capabilities、网络接口及 cgroup v2 的 memory.max、cpu.max、pids.max。只允许 loopback，须有明确配额。未知平台、缺失文件、无限额或超限均失败。记录单元日志及主机版本，另核命名空间和磁盘写保护。普通 `self-test` 输出 `sandbox=null` 只说明恢复内容已验证。

当前 Windows 主机 WSL 仅有两个已停止的 Docker 发行版。未启动 Docker、WSL 或任何服务。实际 Linux 启动、systemd 单元加载、资源强制隔离、满盘、断电、异域恢复、长期浸泡均 **NOT RUN**。本次仅单元配置静态验证和模拟 proc/cgroup 分支通过。Windows 调用 `self-test --require-sandbox` 如期失败。

## 远程前置检查

用本仓库的可编辑安装及 API 依赖执行 [remote_preflight.py](../../tools/ops/remote_preflight.py)。禁止提供正在使用的生产文件或密钥。构建目录为仓库外独立生成的 Vite 静态输出，不得指向用户目录或源码根目录。

```sh
.venv/bin/python -I -B tools/ops/remote_preflight.py
.venv/bin/python -I -B tools/ops/remote_preflight.py --bundle "$ISOLATED_DIST"
```

- 按 [路由 golden](../../tests/characterization/golden/api_routes.json) 重放匿名 GET 请求到[仓库实际中间件](../../src/sigforge/api/auth.py)，下一跳为固定空响应，无网络、无真实路由处理器、无真实账户。输出仅含计数和输入摘要。必须另跑 characterization 验证路由清单的时效。不能把中间件转发数当作运行时可读数据量或漏洞数量。
- 可选构建检查只读取指定目录的静态文本资源，按文本资产路径和内容哈希汇总，查找 Vite 密钥变量与认证头标记。无构建为 `NOT_RUN`。有标记、source map、压缩包、跳过的链接或未知后缀均需复核。单个文件超过 16 MiB 跳过并标记，总量超过 128 MiB 终止扫描。不会回显匹配值。出现认证头标记不代表一定有非空密钥，未命中也不能证明已脱密。必须在隔离构建中去除注入来源并核验构建链和密钥轮换。
- 预检始终没有部署或交易授权。退出码 2 且 JSON 为 `BLOCKED` 表示已完成有限检查、远程条件仍待审批。异常退出码 1 同样禁止部署。此输出不能替代会话认证、逐路由签核、TLS、审计、全测与治理。现有根目录 Docker Compose 仍声明端口映射及密钥环境项，本任务没有修改或运行它。

## 验收记录

在隔离临时目录串行执行，`CI=1`、`PYTHONDONTWRITEBYTECODE=1`。

```sh
.venv/bin/python -B -m unittest -v tests.test_ops_sqlite_snapshot tests.test_ops_remote_preflight
```

- [恢复测试](../../tests/test_ops_sqlite_snapshot.py) 14 项、[远程前检测试](../../tests/test_ops_remote_preflight.py) 6 项共 20 项通过，Ruff E9/F 通过。覆盖真实子进程异常退出留下的合成 WAL、未提交事务、源锁、外键冲突、摘要不符、截断、发布失败、拒绝覆盖、仓库内路径拒绝、资源限制、输出脱敏和中间件来源。
- Windows，Python 3.11.9，SQLite 3.45.1。串行 20 次全新进程运行 self-test，5,615,616 字节快照的摘要均为 `9173cd2f8507eba02549be60f3a991e22e8a07ab0a0d07bac55b7f6617793c1a`。建库含快照中位 281.5 ms、p95 344 ms。恢复及读取中位 109 ms、p95 125 ms。含进程启动与清理总时间中位 531.864 ms、p95 646.121 ms。p95 取排序后第 19 项，不外推到 Linux 或完整研究库。
- 未传构建目录时 `/api/` GET 清单 94 项，匿名请求在中间件层转发 78 项，拒绝 16 项，无其他状态。清单 SHA-256 为 `2e72f7dc62dd98a967d33cf4e4c2d993e2c58db9463d285d314944220f6ca097`，中间件文件为 `3dfc1c96633700395b5dc9969db5a6f18d01f2b558ddb0a208e25fbae92a7ea0`。此清单含原工作树差异，实际版本变化后须重新核验。
- 本轮仓库外最终隔离构建的文本摘要为 `21ba749442666754893b64c1662fe1b1fa5e8bbb266f01ce78e3eb89bdcaae23`。扫描 4 份文本资产，1 份含认证头标记，0 份含 Vite 密钥变量名，未审文件计数为 0。`header_setters` 对匹配的认证头赋值统计出 1 个空白字面量、0 个非空、0 个未知。仅识别直接传入的简单字符串及当前 [apiFetch](../../frontend/src/utils/api.ts) 压缩后紧邻的 `.trim()` 模式，无法覆盖任意 JavaScript 或动态赋值。结果为 `REVIEW_REQUIRED`，远程部署仍为 `BLOCKED`（退出码 2）。构建时提供的空白占位值与标记扫描均不足以证明构建链已完成脱密。

**回滚**　所有工具和单元均为独立新增，无注册、调度、公共表或执行链变更。回退本工作包即可停止使用。若有恢复不一致，保留来源、快照与错误摘要供复核，不覆盖原资料，不以自测通过解除任何门禁。
