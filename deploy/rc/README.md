# RC.2 私有观察节点

仅供独立 Linux 账户离线演练，禁止公网监听、生产密钥、真实数据库挂载。发行编号独立于 Python 包版本。部署前核对 docs/ops/deployment-security-checklist.md 与 HG-AUDIT-1025-13。外部访问仍 BLOCKED。

1. 在干净 Git 导出中用项目锁文件安装前端依赖，无 .env、无 VITE 密钥。执行 TypeScript、Vite build 与前端测试。在同一源码版本根目录执行 `python -B deploy/rc/package.py /absolute/dist /external/rc2.tar.gz`。只打包 HEAD 的指定文件及已验证的独立 dist，不含研究数据（tar 条目采用固定 mtime=0 / uid=0 / gid=0）。用独立可信渠道比对整包 SHA256，内部清单只验证传输完整性。
2. Python 3.12、venv、systemd 用户会话、受信轮包目录（`WHEELHOUSE`）和外部签发的证书由环境提供。`deploy/rc/linux.txt` 已修复 `mpmath==1.3.0`（满足 `sympy==1.14.0`）、补齐 `MarkupSafe==3.0.3` 并移除无二进制轮包的 `sgmllib3k`，86 项依赖均已通过 Linux `aarch64` 与 `x86_64` 二进制轮包核验。解压到全新 `~/sigforge/releases/<revision>` 后在该目录执行 `WHEELHOUSE=/path/to/wheels PIP_NO_INDEX=1 sh deploy/rc/install.sh`（自动校验 `SHA256SUMS`、离线建 venv、执行 `pip check` 并记录 `previous.target`）。
3. `deploy/rc/serve.py` 已切换至只读 `build_observer_app` 入口，与冻结认知决策链和合成模型训练完全隔离：启动与重启不生成任何 `.joblib` 模型、不写 `synthetic_ohlcv` 标志、不创建未使用的预测/评估 SQLite 库。在 `~/sigforge/state/tls` 放置 server.crt（SAN 含 127.0.0.1）、server.key（0600）、clients.crt（专用客户端根）。仅经独立批准后启用 `sigforge-observer` systemd 用户服务，检查 `/health`、`/symbols` 及 `https://127.0.0.1:18371/ui/react/#/trading/observe`。
4. 行情由独立受限进程写入全新的 `~/sigforge/state/public`，运行 `venv/bin/python -IB tools/ops/public_market_capture.py "$HOME/sigforge/state/public" --seconds 120 --rolling`（具备自适应高负荷逐笔轮询、缺号与 `aggTrade` 区间对账且永不伪造原始逐笔、头部裁剪计数与延迟分位输出）。用 STOP 文件结束并核对 `quality.json`。
5. 停服后独立备份 state 中各 SQLite，使用 `tools/ops/sqlite_snapshot.py backup` 和 `restore --sha256` 至新路径逐库核对。回退时停服执行 `sh ~/sigforge/current/deploy/rc/rollback.sh`（自动校验旧版 `SHA256SUMS` 与 `pip check` 后原子切换 `current` 软链）。跨主机公网部署、异机证书轮换及真实 72 小时长稳在获准海外环境前仍为 BLOCKED / NOT_RUN。
6. 离线验证在断外网、loopback 可用、无特权、无用户数据的临时 Linux 环境执行 `venv/bin/python -IB deploy/rc/smoke.py /path/to/inputs`（验证清单、SQLite 合成恢复、临时 mTLS 证书、零模型/零 DB 启动隔离、越权拒绝、强杀重启及 101 次请求 RSS 稳定性）。
