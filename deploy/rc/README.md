# RC 私有观察节点

仅供独立 Linux 账户离线演练，禁止公网监听、生产密钥、真实数据库挂载。发行编号独立于 Python 包版本。部署前核对 docs/ops/deployment-security-checklist.md 与 HG-AUDIT-1025-13。外部访问仍 BLOCKED。

1. 在干净 Git 导出中用项目锁文件安装前端依赖，无 .env、无 VITE 密钥。执行 TypeScript、Vite build 与前端测试。在同一源码版本根目录执行 `python -B deploy/rc/package.py /absolute/dist /external/rc.tar.gz`。只打包 HEAD 的指定文件及已验证的独立 dist，不含研究数据。用独立可信渠道比对整包 SHA256，内部清单只验证传输完整性。
2. Python 3.12、venv、systemd 用户会话、受信轮子源和外部签发的证书由环境提供。解压到全新 `~/sigforge/releases/<revision>` 后在该目录执行 `sh deploy/rc/install.sh`。只在专用空账户首次安装，先记录 current 旧目标。linux.txt 来自隔离环境的版本清单子集，跨主机解析和冷安装待复验。安装失败保留目录排查。禁止用生产凭据补齐依赖。
3. 在 `~/sigforge/state/tls` 放置 server.crt（SAN 含 127.0.0.1）、server.key（0600）、clients.crt（专用客户端根）。浏览器另装客户端身份证书和服务端信任链。客户端私钥不放服务器。不要使用测试证书。仅经独立批准后在本机执行 `systemctl --user daemon-reload`、`systemctl --user start sigforge-observer`。检查 `journalctl --user -u sigforge-observer`、证书有效期、RSS、重启次数和磁盘，连续失败先停服。检查 /health 及 /symbols，地址为 https://127.0.0.1:18371/ui/react/#/trading/observe 。仅两个内层 GET 与静态资源、受限快照可访问，其他页后端不可用。访问日志关闭，避免记录敏感查询。所有受信客户端权限相同，撤销时停服换 CA。
4. 行情由独立受限进程写入全新的 `~/sigforge/state/public`，运行 `venv/bin/python -IB tools/ops/public_market_capture.py "$HOME/sigforge/state/public" --seconds 120 --rolling` 仅限获准公共采集。每次创建新目录，禁止自动重试。用 STOP 文件结束，核对停止状态和缺号。24 小时内按临时留存合同处理。仅把审过的 observation 导出文件原子发布为同目录 campaign.json，不放原始数据和密钥。运行时无研究或下单任务。
5. 使用 `systemctl --user stop sigforge-observer` 停服。独立备份 state 中各 SQLite，使用 tools/ops/sqlite_snapshot.py backup 和 restore --sha256 至新路径，逐库核对，禁止覆盖原库。回退时停服将 current 切回旧版本，使用兼容的隔离状态后再启动。跨库一致性、证书轮换、告警投递和无人值守自启未验收。
6. 离线验证仅在断外网、loopback 可用、无特权、无用户数据的临时 Linux 环境进行。将可信 rc.tar.gz、已审查的 campaign.json 与 live.json 放入独立输入目录。执行 `python -IB deploy/rc/smoke.py /path/to/inputs`。脚本会解包、执行 SQLite 合成恢复、使用临时自签证书、终止并重启自己创建的子进程。
