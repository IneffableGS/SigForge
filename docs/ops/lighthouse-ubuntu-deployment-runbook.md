# SigForge 腾讯云轻量应用服务器部署手册（零基础版）

> 版本：1.5｜2026-12-25（最终收口：完成 `active_klines` `>=2026-12-01` Holdout 无损物理剥离与全链路探索截断加固、异机备份拉回 Windows 归档并收紧 ACL、移除前端构建内嵌 `VITE_SIGFORGE_API_KEY` 改为 `sessionStorage` 会话认证、修正 `WORKBENCH_UNSIGNED_TEMPLATE` 语义及 Linux `/etc/sigforge-owner/owner_signing.key` 最小权限签署路径）  
> 适用环境：Tencent Cloud Lighthouse（非 CVM），2 核 4GB，`Ubuntu 24.04.4 LTS`（`x86_64`），主机名 `<SERVER_HOSTNAME>`，韩国地域，管理员 SSH 用户 `ubuntu`。  
> 部署目标：研究工作台（`:8001`）+ 可选本地观察服务（`:3101`，L2 热力图/资产网络/概率预测/拓扑）、真实市场行情与活跃币种历史数据；Demo 交易实例后置；不启用 Mainnet 实盘交易。

---

## 0. 先阅读：这份手册怎么用

本版已在 **2026-12-23 至 2026-12-24 首轮实机部署**基础上修订，修正了 v1.0–v1.2 中的全部偏差，并将部署过程中实际遇到的报错、根因、验证命令与防坑点完整沉淀到对应章节及第 21 章。

**关键事实修正（相比 v1.0）：**
1. Linux 服务用户名/组名为 **`sf`**（不是 `sigforge`），家目录为 **`/var/lib/sigforge`**，shell 为 `/usr/sbin/nologin`（无密码、无 `sudo`）。
2. `/opt/sigforge` 直接为 Git 仓库根目录（不再嵌套 `/opt/sigforge/source`）；构建工具目录位于仓库外的 **`/opt/sigforge-tools`**。
3. GitHub 默认分支已从 `integrated` 切换为 **`main`**（无 `origin/integrated`）。
4. 后端启动**必须**安装 `.[api,campaign]`（仅装 `.[api]` 会因 `scipy` 缺失崩溃）。
5. 云端必须覆盖 `config/sigforge.yaml` 中残留的 Windows 本地代理 `127.0.0.1:7890`（通过 `/etc/sigforge/research.env` 置空 `HTTP_PROXY=`/`HTTPS_PROXY=` 并设 `NO_PROXY=*`）。
6. **`L2 流动性热力图`**等实时观察功能依赖独立 Node.js 服务 `server.ts`（`:3101`，`sigforge-observation.service`）和 `SIGFORGE_OBSERVATION_PORT=3101`。
7. **`/api/binance/tickers` 不带参数时**依赖固定相对路径 `/opt/sigforge/data/universe/binance_index20_v1.json`（不随 `--data-dir` 改变），缺失时 fail-closed 返回空 `tickers: {}`。
8. 历史状态严格区分 `VERIFIED` / `NOT_CONFIRMED` / `NOT RUN`，未在实机确认的步骤不宣称通过。

### 0.1 三个操作位置

| 标记 | 在哪里执行 | 如何打开 |
| --- | --- | --- |
| 【Windows】 | 你自己的电脑 | 开始菜单搜索 PowerShell |
| 【Ubuntu】 | 腾讯云服务器 | 已登录的 SSH 窗口（提示符 `ubuntu@<SERVER_HOSTNAME>:~$`），或腾讯云网页终端 |
| 【控制台】 | 腾讯云 / GitHub 网页 | 浏览器中打开对应控制台 |

### 0.2 常用操作与命名约定

- 一次执行一个代码块，按 Enter；报错即停，不要盲目继续执行下一步。
- `sudo` 只能在 **`ubuntu`** Shell 下执行；若提示符变成 `sf@...`，先执行 `exit` 退回 `ubuntu`（`sf` 无密码且禁止赋予 `sudo`）。
- 使用 `nano` 修改文件：`Ctrl+O` 保存 → Enter 确认 → `Ctrl+X` 退出。
- **不要**把服务器密码、SSH 私钥、Binance API Key/Secret、`SIGFORGE_API_KEY`、完整 `.env`、**真实余额/持仓响应体**发到聊天记录或提交进 Git。
- **命名区分**：
  - Linux 登录管理员：`ubuntu`
  - Linux 服务用户/组：**`sf`**（家目录 `/var/lib/sigforge`，shell `/usr/sbin/nologin`）
  - 仓库根目录：**`/opt/sigforge`**
  - 构建工具目录：**`/opt/sigforge-tools`**（仓库外，不污染 `git status`）
  - 数据/配置/日志目录：`/data/sigforge`、`/etc/sigforge`、`/var/log/sigforge`
  - Python 包也注册了名为 `sf` 的控制台脚本；手册统一写 `/opt/sigforge/.venv/bin/python -m sigforge.cli.main`，避免和用户名混淆。

### 0.3 部署进度清单

- [x] 1. 查看实例系统信息、磁盘、内存、Swap（`VERIFIED`；控制台防火墙与流量包规则待控制台复核）
- [x] 2. 验证基础工具版本、UTC/NTP 同步、确认已有 `5.9Gi` Swap
- [x] 3. 启用 UFW（仅放行 `22/tcp`）、验证新窗口 SSH、建立服务用户 `sf` 与目录
- [x] 4. 统一 `/opt/sigforge` 属主为 `sf:sf`，创建 `/opt/sigforge-tools`，核清原装默认 `nginx`
- [x] 5. 修正 `sf` 只读 Deploy Key（归属 `IneffableGS/SigForge`），更新 `/opt/sigforge` 至 `main`
- [x] 6. 安装 `uv` 与 Node `v24.13.0`，重建 Python 3.11 `.venv`（`.[api,campaign]`），构建 `/ui/react/`
- [x] 7. 配置 `/etc/sigforge/research.env`（含 `NO_PROXY=*` 覆盖 `7890` 代理、`SIGFORGE_API_KEY`），验证 `sigforge-research.service` 与 Binance 只读账户连通（`HTTP 200`, `authenticated: true`）
- [x] 8. 修复 `D:\your-key.pem` Windows ACL 权限并验证 `D:\SigForge-cloud-connect.bat` SSH 隧道（`:18001`）
- [x] 9. 确认 `sigforge-observation.service`（`:3101`）及 L2 流动性热力图恢复实时数据（`VERIFIED`：`history_len=420, status=LIVE`）
- [x] 10. 确认 `binance_index20_v1.json` 生成及 `/opt/sigforge/data/universe/` 软链后，市场工作台最新价/行情源时间恢复正常（`VERIFIED`：默认 `/api/binance/tickers` 返回 `count=10, missing=[]`；零重启生效）
- [x] 11. 完成 `sync_active_klines.py` 增量同步升级、`sync_forward_aux.py`（Funding / Mark 1h / Minute CVD / 合约规则快照）、Holdout 隔离目录与 systemd timer 启用及幂等复跑验证（`VERIFIED`）
- [x] 12. 在线一致性备份（SQLite Online Backup API）、隔离目录恢复演练与异机冷备拉回 Windows（`VERIFIED`：13/13 SQLite `ok`、21/21 清单通过；已拉回 `D:\SigForge-archive\cloud-backups-20261225\`，SHA256 `MATCH` 且 NTFS ACL 仅限所有者/SYSTEM/Administrators）
- [ ] 13. 重启自动恢复验收、24h 基础运行（已自然稳跑 46h+ `NRestarts=0`）及 72h 长稳验证（未满 72h 不标通过）
- [ ] 14. 腾讯云网页控制台核对防火墙规则（仅留 `22/tcp`）与月流量包规则
- [ ] 15. 有余量时再独立评估 Demo 交易实例

---

## 1. 认识部署架构和实机状态

### 1.1 已核实配置与当前现状

| 项目 | 实机状态（2026-12-23 / 24） |
| --- | --- |
| 云产品 | 腾讯云轻量应用服务器 Lighthouse（非 CVM） |
| 主机名 | `<SERVER_HOSTNAME>` |
| CPU / 内存 | 2 核 / `3.6Gi`（初始约 `610–616Mi` 已用，`3.0Gi` 可用） |
| Swap | `5.9Gi`（`/swap.img` `1.9G` prio `-2` + `/swapfile` `4G` prio `-3`，均已存在） |
| 操作系统 / 架构 | `Ubuntu 24.04.4 LTS (Noble Numbat)` / `x86_64` |
| 地域 | 韩国 |
| 系统盘 / 独立数据盘 | `/dev/vda2` ext4 `59G`（初始已用 `11G`，可用 `46G`，19%）／**无独立数据盘** |
| 带宽 / 月流量 | `30Mbps` / `1536GB/月`（控制台记录，未由 SSH 独立核验） |
| 公网 IP / 登录用户 | `<SERVER_IP>` / `ubuntu`（SSH 端口 `22`） |
| `sshd` 关键配置 | `port 22`、`allowtcpforwarding yes`、`permitrootlogin yes`、`passwordauthentication yes`、`pubkeyauthentication yes` |
| UFW 防火墙 | `active`：默认入站 `deny`，出站 `allow`，仅放行 `22/tcp`（IPv4/IPv6） |
| 服务用户 | `sf`（`uid=999`, `gid=988`, 家目录 `/var/lib/sigforge`, shell `/usr/sbin/nologin`） |
| 系统工具 / 时间 | `git 2.43.0`、`Python 3.12.3`、`sqlite3 3.45.1`；UTC 时区，NTP `active` 已同步 |
| 仓库路径 / 默认分支 | `/opt/sigforge`（`git@github.com:IneffableGS/SigForge.git`，分支 **`main`**） |
| Python 环境 | `/opt/sigforge/.venv`（`Python 3.11`，已装 `.[api,campaign]`，实测 `scipy 1.17.1`、`statsmodels 0.15.0`；旧 3.12 环境保留为 `.venv.py312.bak`） |
| 前端与 Node 工具 | `/opt/sigforge-tools/node-v24.13.0-linux-x64`；`frontend/` 使用 `package-lock.json`（npm） |
| 服务端口 | Python 研究 API `127.0.0.1:8001`（托管 `/ui/react/`）；Node 观察服务 `127.0.0.1:3101`（可选，供热力图等）；Demo `:8000` 暂不启动 |

### 1.2 部署架构（SSH 隧道，不暴露公网 Web 端口）

```text
你的 Windows 浏览器 (http://127.0.0.1:18001/ui/react/)
              │
              │ SSH 加密隧道（端口 22，D:\your-key.pem）
              ▼
腾讯云 Lighthouse / Ubuntu (<SERVER_HOSTNAME>)
              │
              ├── sigforge-research.service (127.0.0.1:8001, User=sf)
              │     ├── React 静态页面 (/ui/react/ ← /opt/sigforge/frontend/dist)
              │     ├── Python API (直连 Binance; SIGFORGE_API_KEY 保护敏感 GET)
              │     ├── /opt/sigforge/data/universe/binance_index20_v1.json (软链)
              │     └── SQLite / 活跃币种 K 线 (/data/sigforge/research/)
              │
              └── sigforge-observation.service (127.0.0.1:3101, User=sf, 可选)
                    └── server.ts (直连 Binance @depth@500ms / @aggTrade → 热力图/资产网络/拓扑)

Demo 服务 :8000 暂不启动；UFW 与云防火墙均不开放 80/443/3101/8000/8001。
```

### 1.3 2C4G 运行策略

| 功能 | 初始策略 |
| --- | --- |
| 研究 API、页面、公共行情 | 单研究实例（`CPUQuota=150%`, `MemoryHigh=1536M`, `MemoryMax=2304M`） |
| Node 观察服务（`:3101`） | 独立限额（`CPUQuota=50%`, `MemoryHigh=512M`, `MemoryMax=768M`），初期 1–3 个标的 |
| 回测、因子研究 | 一次仅一个重任务；`--workers 2`；大规模训练留在本地 |
| 数据存储 | 活跃币种 `1d/4h/1h/15m` 仅 ~`0.8–1.2 GB` 可长期留存；`1m`（约 `9–14 GB`）独立成库并设 `--min-free-gb 10` 刹车 |

> **安全边界提醒**（`docs/ops/deployment-security-checklist.md`，决策 `HG-AUDIT-1025-13`）：当前版本仍为本地单用户安全模型，未满足公网暴露 6 项硬前提前，**严禁**将 `8001` / `3101` 改为 `0.0.0.0` 或直接放行公网端口。

---

## 2. 检查腾讯云实例与 SSH

| 项目 | 记录 |
| --- | --- |
| 公网 IP（仅自己保存） | `<SERVER_IP>` |
| 实例记录名 / 实机 SSH 用户 | `<INSTANCE_NAME>` / **`ubuntu`** |
| SSH 端口 | `22`（`allowtcpforwarding yes` 已核实） |
| 地域 | 韩国 |
| 系统盘 / 独立数据盘 | SSD `60GB`（实机 `59G`，初始可用 `46G`）／无独立数据盘 |
| 峰值带宽 / 月流量 | `30Mbps` / `1536GB/月`（待控制台复核超额规则） |

Windows 登录命令：

```powershell
ssh -i "D:\your-key.pem" -o IdentitiesOnly=yes ubuntu@<SERVER_IP>
```

> **Windows `.pem` 私钥权限坑（已实踩）**：若 Windows OpenSSH 仍提示输入密码，先用 `icacls "D:\your-key.pem"` 检查是否残留 `Authenticated Users` / `BUILTIN\Users` 显式权限：
> ```powershell
> icacls "D:\your-key.pem" /inheritance:r
> icacls "D:\your-key.pem" /remove "NT AUTHORITY\Authenticated Users" "BUILTIN\Users"
> ssh -i "D:\your-key.pem" -o IdentitiesOnly=yes -o BatchMode=yes ubuntu@<SERVER_IP> "echo OK"
> ```

---

## 3. 基础工具与时间同步

### 步骤 3.1：补装基础依赖（不改系统 `/usr/bin/python3`）

```bash
sudo apt update
sudo apt install -y git curl wget ca-certificates \
  build-essential pkg-config python3 python3-venv python3-pip \
  python3-dev sqlite3 libsqlite3-dev libssl-dev libffi-dev libgomp1 \
  unzip zip xz-utils rsync jq htop tree tmux ufw sysstat lsof
```

不要使用 `sudo pip install` 安装项目包。

### 步骤 3.2：UTC 与 NTP（已完成）

```bash
sudo timedatectl set-timezone UTC
sudo timedatectl set-ntp true
timedatectl status
```

实机已确认 `Time zone: UTC`、`System clock synchronized: yes`、`NTP service: active`。

---

## 4. Swap 交换空间（已完成，跳过创建）

实机已确认存在 **`5.9Gi` Swap**（`/swap.img` `1.9G` prio `-2` + `/swapfile` `4G` prio `-3`）。**严禁再执行 `fallocate`/`mkswap`/`swapon` 覆盖 `/swapfile`。** 可选检查 `cat /proc/sys/vm/swappiness`，如需调优再写 `/etc/sysctl.d/99-sigforge.conf`（`vm.swappiness=10`）。

---

## 5. 防火墙、`nginx` 与 SSH 安全

### 步骤 5.1：腾讯云控制台防火墙（待控制台核对）

【控制台】<https://console.cloud.tencent.com/lighthouse/instance/index> → 防火墙：仅保留必要 `22/tcp`，**不开放** `80/443/3000/3001/3101/8000/8001`。

### 步骤 5.2：Ubuntu UFW（已完成）

已确认 `active`：默认拒绝入站、允许出站，仅放行 `22/tcp`（IPv4/IPv6）。

### 步骤 5.3：停用原装默认 `nginx`（可选，推荐）

已核查 `/etc/nginx/conf.d/` 为空、`/etc/nginx/sites-enabled/default` 仅指向 Ubuntu 原装欢迎页（`server_name _;`、`root /var/www/html;`），SigForge 初次部署不使用它：

```bash
sudo systemctl disable --now nginx
sudo ss -lntp | grep ':80 ' || echo '80 端口已释放'
```

### 步骤 5.4：SSH 加固（可选，后置）

保持 `allowtcpforwarding yes`（SSH 隧道必需）；确认密钥登录与控制台救援稳妥后，再按需关闭 `PermitRootLogin` 和 `PasswordAuthentication`。

---

## 6. 服务用户 `sf`、目录与仓库属主统一

```bash
# 已建立：uid=999(sf) gid=988(sf), 家目录 /var/lib/sigforge, shell /usr/sbin/nologin
id sf || sudo useradd --system --create-home \
  --home-dir /var/lib/sigforge --shell /usr/sbin/nologin sf

# 确保外层目录存在且权限正确
sudo install -d -m 750 -o sf -g sf /opt/sigforge /opt/sigforge-tools \
  /data/sigforge /data/sigforge/research /data/sigforge/demo /var/log/sigforge
sudo install -d -m 700 -o root -g root /data/sigforge/backups /etc/sigforge

# 若 /opt/sigforge 内已有 ubuntu 属主的旧仓库，必须统一递归属主（否则触发 dubious ownership）
sudo chown -R sf:sf /opt/sigforge
sudo ls -ld /opt/sigforge /opt/sigforge/.git /opt/sigforge-tools /data/sigforge/research
```

> **踩坑备忘**：
> - 不要用 `git config --global --add safe.directory /opt/sigforge` 绕过属主不一致——后续 `fetch`/`checkout`/`npm ci` 仍会报 `Permission denied`。
> - 切换 `sf` 临时 Shell 后若要运行 `less`，使用 `SHELL=/bin/bash less AGENTS.md` 或 `cat AGENTS.md`（因为 `sf` 的 `$SHELL` 为 `/usr/sbin/nologin`，`lesspipe` 会报 `This account is currently not available.`）。

目录约定（全部位于系统盘 `/dev/vda2`）：

```text
/opt/sigforge/            Git 仓库根目录、.venv、frontend/dist、data/universe/binance_index20_v1.json (软链)
/opt/sigforge-tools/      uv、Node 等构建工具（仓库外，不污染 git status）
/etc/sigforge/            research.env 等运行配置（root:root, 600）
/data/sigforge/research/  研究正式数据（active_klines、universe、crypto_index、strategy_builder 等）
/data/sigforge/demo/      未来独立 Demo 数据
/data/sigforge/backups/   备份（root 管理，700）
/var/log/sigforge/        应用日志
/var/lib/sigforge/        sf 用户家目录（含 .ssh）
```

---

## 7. 配置 `sf` 只读 Deploy Key 并更新仓库到 `main`

### 步骤 7.1：生成专用只读密钥

```bash
sudo -u sf -H mkdir -p /var/lib/sigforge/.ssh
sudo chmod 700 /var/lib/sigforge/.ssh
# 无同名密钥时生成
sudo -u sf -H ssh-keygen -t ed25519 -f /var/lib/sigforge/.ssh/id_ed25519 -C sigforge-lighthouse
sudo cat /var/lib/sigforge/.ssh/id_ed25519.pub
```

【GitHub 网页】打开 **`IneffableGS/SigForge`** → `Settings` → `Deploy keys` → `Add deploy key`，粘贴公钥整行，**不勾选 Allow write access**。

> **踩坑备忘**：GitHub **不允许同一把 Deploy Key 绑两个仓库**。若 `ssh -T git@github.com` 返回 `Hi IneffableGS/IntelliDiff!` 等错误仓库名且 `git fetch` 报 `ERROR: Repository not found.`，须先从错误仓库删除该密钥，再重新添加到 `IneffableGS/SigForge`。

验证：

```bash
sudo -u sf -H ssh -T git@github.com
# 预期：Hi IneffableGS/SigForge! You've successfully authenticated, but GitHub does not provide shell access.
```

### 步骤 7.2：拉取 `main` 并固定已验收提交（兼容旧 `integrated` 克隆）

```bash
sudo -u sf -H bash
cd /opt/sigforge
pwd    # 务必确认在 /opt/sigforge（不要在 /home/ubuntu 跑 git 命令）

git fetch --prune origin
git remote set-head origin -a
APPROVED_SHA=49922208b75d9c49bc93c2dbd031390cc793e13f   # 替换为最新已验收 Commit SHA
git rev-parse --verify "${APPROVED_SHA}^{commit}"
git checkout --detach "$APPROVED_SHA"
git log -1 --oneline
# 可选：安全删除旧本地 integrated 分支名（已被 main 完全包含时 -d 会成功）
git branch -d integrated 2>/dev/null || true
exit
```

---

## 8. 项目专属核验（已核实基准）

| 项目 | 已核验基准 |
| --- | --- |
| 默认分支 | `main`（远端已无 `integrated`） |
| Python 版本与 extras | `requires-python = ">=3.11"`（本地 `3.11.9`）；无 `uv.lock`；启动服务必须 **`-e ".[api,campaign]"`**（`mount_frontend` 启动时无条件导入 `scipy`） |
| Node 与锁文件 | 本地 `v24.13.0`；`frontend/` 与根目录均使用 **`package-lock.json`（npm）** |
| 前端 build 与静态路径 | `SIGFORGE_BASE=/ui/react/ npm run build` → `frontend/dist` |
| 研究 CLI | `/opt/sigforge/.venv/bin/python -m sigforge.cli.main serve --host --port --config-dir --data-dir --no-watch` |
| 研究 `--config-dir` | `/opt/sigforge/config`（`soak_demo`/`small_live` 为 Frozen Zone，研究勿用） |
| 观察服务（`:3101`） | 根目录 `server.ts`（`npm ci` + `npm run dev:api`）；Python 通过 `SIGFORGE_OBSERVATION_PORT=3101` 转发 |
| 代理坑 | `config/sigforge.yaml` 中 `data_proxy` 写死 Windows 本机 `http://127.0.0.1:7890`，云端须置空覆盖 |
| 默认 tickers 合同 | `src/sigforge/api/binance_market_contracts.py` 硬编码相对路径 `data/universe/binance_index20_v1.json` |
| 内部鉴权 | `src/sigforge/api/auth.py` 对 `/api/binance/account`、`/api/binance/test-connection`、`/api/experimental` 等敏感 GET 默认返回 401，需 `SIGFORGE_API_KEY` |

---

## 9. 重建 Python 3.11 后端虚拟环境（含 `.[api,campaign]`）

```bash
sudo -u sf -H bash
export SHELL=/bin/bash
python3 -m venv /opt/sigforge-tools/uv-env
/opt/sigforge-tools/uv-env/bin/python -m pip install uv
export PATH="/opt/sigforge-tools/uv-env/bin:$PATH"

cd /opt/sigforge
test -d .venv && mv .venv .venv.py312.bak
uv python install 3.11
uv venv --python 3.11 .venv
uv pip install --python .venv/bin/python -e ".[api,campaign]"
uv pip check --python .venv/bin/python
.venv/bin/python -c 'import sigforge, numpy, pandas, fastapi, uvicorn, scipy, statsmodels; print("OK", scipy.__version__, statsmodels.__version__)'
.venv/bin/python -m sigforge.cli.main serve --help
exit
```

> **踩坑备忘**：
> - 仅装 `.[api]` 启动必崩：`ModuleNotFoundError: No module named 'scipy'`（调用链：`mount_frontend → bridge_factor_proposals → ... → sequential_evaluation.py:25`）。
> - 日志中的 `chromadb 未安装`（`memory`）与 `scikit-learn not installed`（`prediction` / Evidence Freeze）为**非致命提示**，2C4G 不要安装。
> - 建议留档快照：`.venv/bin/python -m pip freeze > /opt/sigforge-tools/pip-freeze-$(date -u +%Y%m%d).txt`。

---

## 10. 安装 Node `v24.13.0` 并构建前端（含根目录观察服务依赖）

```bash
sudo -u sf -H bash
cd /opt/sigforge-tools
NODE_VERSION=v24.13.0
NODE_FILE="node-${NODE_VERSION}-linux-x64.tar.xz"
curl -fLO "https://nodejs.org/dist/${NODE_VERSION}/${NODE_FILE}"
curl -fLO "https://nodejs.org/dist/${NODE_VERSION}/SHASUMS256.txt"
grep "  ${NODE_FILE}$" SHASUMS256.txt | sha256sum -c -
# 确认输出 OK 再解压
tar -xJf "$NODE_FILE"
export PATH="/opt/sigforge-tools/node-${NODE_VERSION}-linux-x64/bin:$PATH"

# 1) 构建前端静态资源（必须带 SIGFORGE_BASE=/ui/react/）
cd /opt/sigforge/frontend
npm ci
export NODE_OPTIONS='--max-old-space-size=2048'
SIGFORGE_BASE=/ui/react/ npm run build
ls -lah dist

# 2) 安装根目录 Node 观察服务依赖（供 L2 热力图/资产网络/概率预测/拓扑）
cd /opt/sigforge
npm ci
exit
```

> **单引号坑备忘**：若写成单引号 `export PATH='...:\$PATH'`，`\$PATH` 不会展开，会冲掉 `/bin:/usr/bin` 并报 **`npm error enoent spawn sh ENOENT`**。请始终在双引号内写 `export PATH="/opt/sigforge-tools/node-v24.13.0-linux-x64/bin:\$PATH"`。
>
> **关于 `VITE_SIGFORGE_API_KEY`**：按安全清单，默认**不要**将 key 打包进前端 JS。仅当你**绝对确认**服务只监听 `127.0.0.1` 且通过私有 SSH 隧道单人访问、并希望在浏览器内查看账户面板时，才在构建命令前附带 `VITE_SIGFORGE_API_KEY="$TOKEN"`（切勿把 `BINANCE_API_KEY` / `BINANCE_API_SECRET` 写进任何 `VITE_*` 变量）。

---

## 11. 配置 `/etc/sigforge/research.env`（关键：覆盖本地代理 + 内部鉴权）

【Ubuntu，管理员 `ubuntu` Shell】

```bash
sudo install -m 600 -o root -g root /dev/null /etc/sigforge/research.env
TOKEN=$(openssl rand -hex 32)
sudo tee /etc/sigforge/research.env >/dev/null <<EOF
TZ=UTC
PYTHONUNBUFFERED=1
PYTHONFAULTHANDLER=1
OMP_NUM_THREADS=1
OPENBLAS_NUM_THREADS=1
MKL_NUM_THREADS=1
NUMEXPR_NUM_THREADS=1
# 覆盖 config/sigforge.yaml 中残留的 Windows 本地代理 http://127.0.0.1:7890，确保云端直连 Binance
HTTP_PROXY=
HTTPS_PROXY=
http_proxy=
https_proxy=
NO_PROXY=*
no_proxy=*
# SigForge 后端敏感 GET 鉴权令牌（随机生成，非 Binance Key）
SIGFORGE_API_KEY=$TOKEN
# 转发 /api/stream/orderbook 等观察接口到本地 Node 服务
SIGFORGE_OBSERVATION_PORT=3101
EOF
sudo chmod 600 /etc/sigforge/research.env
```

**（可选）Binance 只读账户诊断 Key**：
- 拉取公开 K 线与跑回测**完全不需要** Binance API Key；
- 如确需在云端查看账户只读状态，仅勾选 **Enable Reading**（关闭现货/合约交易与提现），IP 白名单绑定 `<SERVER_IP>`，再追加两行到 `/etc/sigforge/research.env`：
  ```ini
  BINANCE_API_KEY=你的64位只读Key
  BINANCE_API_SECRET=你的64位只读Secret
  ```
- **不要重复执行** `openssl rand` 往文件里追加第二行 `SIGFORGE_API_KEY=`。

---

## 12. 测试网络与直连验证

```bash
date -u
echo "IPv4: $(curl -4 -fsS --max-time 10 https://api.ipify.org)"
getent hosts github.com pypi.org api.binance.com fapi.binance.com
curl -fsS --connect-timeout 10 --max-time 20 https://api.binance.com/api/v3/ping
curl -fsS --connect-timeout 10 --max-time 20 https://fapi.binance.com/fapi/v1/time
curl -fsS --max-time 20 'https://fapi.binance.com/fapi/v1/ticker/price?symbol=BTCUSDT'
```

---

## 13. 创建并启动 systemd 服务（研究 API + 可选观察服务）

### 步骤 13.1：主研究服务 `sigforge-research.service`（`:8001`）

```bash
sudo install -d -m 750 -o sf -g sf /data/sigforge/research-smoke /data/sigforge/research/strategy_builder

sudo tee /etc/systemd/system/sigforge-research.service >/dev/null <<'EOF'
[Unit]
Description=SigForge Research Service
Wants=network-online.target
After=network-online.target
RequiresMountsFor=/data/sigforge/research
StartLimitIntervalSec=300
StartLimitBurst=3

[Service]
Type=simple
User=sf
Group=sf
WorkingDirectory=/opt/sigforge
EnvironmentFile=/etc/sigforge/research.env
ExecStart=/opt/sigforge/.venv/bin/python -m sigforge.cli.main serve --config-dir /opt/sigforge/config --data-dir /data/sigforge/research --host 127.0.0.1 --port 8001 --no-watch
Restart=on-failure
RestartSec=15
TimeoutStopSec=60
KillSignal=SIGTERM
CPUAccounting=true
MemoryAccounting=true
CPUQuota=150%
MemoryHigh=1536M
MemoryMax=2304M
MemorySwapMax=1024M
Nice=5
NoNewPrivileges=true
PrivateTmp=true
UMask=0027
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF
```

（首次空白冒烟时可将两处 `/data/sigforge/research` 临时替换为 `/data/sigforge/research-smoke`，确认无误再切回正式目录。本机 `/data` 位于系统盘 `/dev/vda2`，不要加 `ConditionPathIsMountPoint=/data`。）

### 步骤 13.2：Node 观察服务 `sigforge-observation.service`（`:3101`，解决 L2 热力图 `UNAVAILABLE`）

```bash
sudo tee /etc/systemd/system/sigforge-observation.service >/dev/null <<'EOF'
[Unit]
Description=SigForge Local Observation Service (Node)
Wants=network-online.target
After=network-online.target
StartLimitIntervalSec=300
StartLimitBurst=3

[Service]
Type=simple
User=sf
Group=sf
WorkingDirectory=/opt/sigforge
EnvironmentFile=/etc/sigforge/research.env
Environment=PATH=/opt/sigforge-tools/node-v24.13.0-linux-x64/bin:/usr/local/bin:/usr/bin:/bin
Environment=SIGFORGE_NODE_PORT=3101
Environment=SIGFORGE_PYTHON=/opt/sigforge/.venv/bin/python
Environment=SIGFORGE_STRATEGY_BUILDER_DIR=/data/sigforge/research/strategy_builder
ExecStart=/opt/sigforge-tools/node-v24.13.0-linux-x64/bin/npm run dev:api
Restart=on-failure
RestartSec=10
TimeoutStopSec=30
KillSignal=SIGTERM
CPUQuota=50%
MemoryHigh=512M
MemoryMax=768M
Nice=5
NoNewPrivileges=true
PrivateTmp=true
UMask=0027
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF
```

### 步骤 13.3：启动并验证

```bash
sudo systemd-analyze verify /etc/systemd/system/sigforge-research.service /etc/systemd/system/sigforge-observation.service
sudo systemctl daemon-reload
sudo systemctl enable --now sigforge-observation sigforge-research
sleep 5
sudo ss -lntp | grep -E ':(3101|8001)\b'
curl -i http://127.0.0.1:8001/health
curl -I http://127.0.0.1:8001/ui/react/
curl -sS --max-time 10 'http://127.0.0.1:8001/api/market/orderbook/snapshot?symbol=BTCUSDT' | head -c 300; echo
```

若配置了 Binance 只读 Key，用 `SIGFORGE_API_KEY` 单独验证（**不要把完整账户返回贴出去**）：

```bash
TOKEN=$(sudo grep '^SIGFORGE_API_KEY=' /etc/sigforge/research.env | tail -n 1 | cut -d= -f2-)
curl -s -H "X-API-Key: $TOKEN" http://127.0.0.1:8001/api/binance/account | python3 -c "import sys,json; d=json.load(sys.stdin)['account']; print({k:d.get(k) for k in ('connected','authenticated','reason','authError')})"
```

预期：`{'connected': True, 'authenticated': True, 'reason': None, 'authError': None}`。

---

## 14. 初始化基础数据（加密 20 指数合同 + 活跃币种全历史 K 线）

### 步骤 14.1：修复工作台 `最新价 · 读取失败`（生成 `binance_index20_v1.json` 并软链）

`/api/binance/tickers` 不带 `?symbols=` 时读取相对路径 **`/opt/sigforge/data/universe/binance_index20_v1.json`**（缺失时 fail-closed 返回 `{"tickers":{},"missingSymbols":[]}`）：

```bash
sudo -u sf -H env HTTP_PROXY= HTTPS_PROXY= http_proxy= https_proxy= NO_PROXY='*' no_proxy='*' \
  /opt/sigforge/.venv/bin/python /opt/sigforge/scripts/research/build_crypto_index.py \
  --data-dir /data/sigforge/research --start 2023-01

sudo install -d -m 750 -o sf -g sf /opt/sigforge/data /opt/sigforge/data/universe
sudo -u sf -H ln -sfn /data/sigforge/research/universe/binance_index20_v1.json \
  /opt/sigforge/data/universe/binance_index20_v1.json

# 无需重启后端，立即验证默认 tickers 已返回真实价格
curl -sS 'http://127.0.0.1:8001/api/binance/tickers' | head -c 500; echo
```

### 步骤 14.2：拉取 100+ 活跃币种自上线以来的 `1d / 4h / 1h / 15m / 1m`（剔除已下架币种）

使用新增轻量脚本 `scripts/research/sync_active_klines.py`：
- **仅保留** `status == "TRADING"`、`contractType == "PERPETUAL"`、`underlyingType == "COIN"`、`quoteAsset == "USDT"`（实测剔除 `143` 个非交易/下架合约与 `261` 个非永续/非币种合约，剩 `510` 个活跃币种；按 24h USDT 成交额取 `--top-n 100`，名单固化至 `universe_snapshot.json`）。
- **紧凑存储**：每周期独立 SQLite（整型 `symbol_id` + `PRIMARY KEY (symbol_id, ts) WITHOUT ROWID`），内置 `--min-free-gb 10` 磁盘保护刹车。
- **2026-12-23 `--dry-run` 实测估算（100 币自上线日 `onboardDate` 起）**：`1d` ~`0.01 GB`、`4h` ~`0.04 GB`、`1h` ~`0.16 GB`、`15m` ~`0.62 GB`、`1m` ~`9.32 GB`（实际含页开销建议预留 1.2–1.4×）。
- **方法学提醒**：剔除已下架合约适合研究当前可交易资产，但历史回测存在幸存者偏差。

> 若脚本尚未随 `git pull` 落到服务器，先从 Windows 上传：
> `scp -i "D:\your-key.pem" -o IdentitiesOnly=yes D:\SigForge\scripts\research\sync_active_klines.py ubuntu@<SERVER_IP>:~/`
> `sudo install -m 644 -o sf -g sf ~/sync_active_klines.py /opt/sigforge/scripts/research/sync_active_klines.py`

【Ubuntu，推荐用绝对路径 + 显式清空代理环境变量】：

```bash
# 1) 预演选币与磁盘估算
sudo -u sf -H env HTTP_PROXY= HTTPS_PROXY= http_proxy= https_proxy= NO_PROXY='*' no_proxy='*' \
  /opt/sigforge/.venv/bin/python /opt/sigforge/scripts/research/sync_active_klines.py \
  --out-dir /data/sigforge/research/active_klines \
  --top-n 100 --intervals 1d 4h 1h 15m 1m --dry-run

# 2) 拉取 1d/4h/1h/15m（约 0.8 GB）
sudo -u sf -H env HTTP_PROXY= HTTPS_PROXY= http_proxy= https_proxy= NO_PROXY='*' no_proxy='*' \
  /opt/sigforge/.venv/bin/python /opt/sigforge/scripts/research/sync_active_klines.py \
  --out-dir /data/sigforge/research/active_klines \
  --top-n 100 --intervals 1d 4h 1h 15m --workers 2 --min-free-gb 10

# 3) 按需单独拉取 1m（支持 --1m-top 20 --1m-start 2024-01-01 控制体积，可断点续传）
sudo -u sf -H env HTTP_PROXY= HTTPS_PROXY= http_proxy= https_proxy= NO_PROXY='*' no_proxy='*' \
  /opt/sigforge/.venv/bin/python /opt/sigforge/scripts/research/sync_active_klines.py \
  --out-dir /data/sigforge/research/active_klines \
  --top-n 100 --intervals 1m --workers 2 --min-free-gb 10
```

### 步骤 14.3：按需补充其他基础数据（不含旧研究账本）

```bash
# 加密 20 日/周因子面板
sudo -u sf -H env HTTP_PROXY= HTTPS_PROXY= http_proxy= https_proxy= NO_PROXY='*' no_proxy='*' \
  /opt/sigforge/.venv/bin/python /opt/sigforge/scripts/research/build_index_panels.py --data-dir /data/sigforge/research

# 币安上新/下架公告
sudo -u sf -H env HTTP_PROXY= HTTPS_PROXY= http_proxy= https_proxy= NO_PROXY='*' no_proxy='*' \
  /opt/sigforge/.venv/bin/python /opt/sigforge/scripts/ops/sync_binance_announcements.py \
  --data-dir /data/sigforge/research --config-dir /opt/sigforge/config
```

> 说明：如需要**包含已下架合约**的无幸存者偏差研究池，再使用 `build_research_universe.py`、`download_daily_ohlc.py`、`research_universe_derivatives.py`、`build_research_panels.py`；若严格只研究在交易币种，不要运行上述包含下架币种的脚本。

### 步骤 14.4：若未来需要迁移 Windows 历史数据（备用）

务必停写一致性快照（或 SQLite Backup API），禁止运行中直拷启用 WAL 的 `.db` 或删除 `-wal`；打包附带 `SHA256SUMS.txt` 校验后再 `rsync` 至 `/data/sigforge/research/` 并 `chown -R sf:sf`，再以 `sudo -u sf sqlite3 -readonly ... 'PRAGMA integrity_check;'` 核验。

---

## 15. Windows 浏览器打开云端 SigForge（双击 `.bat`）

已创建 `D:\SigForge-cloud-connect.bat`（纯 ASCII + CRLF，使用 `D:\your-key.pem` + `-o IdentitiesOnly=yes`）：

```bat
@echo off
title SigForge Cloud Connection
if not exist "D:\your-key.pem" (
    echo [ERROR] Key file not found: D:\your-key.pem
    pause
    exit /b 1
)
echo Starting SSH tunnel to SigForge cloud (<SERVER_IP>)...
echo Open in browser: http://127.0.0.1:18001/ui/react/
echo Keep this window open while using SigForge. Press Ctrl+C or close window to disconnect.
echo.
ssh -i "D:\your-key.pem" -o IdentitiesOnly=yes -N -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -o ServerAliveCountMax=3 -L 127.0.0.1:18001:127.0.0.1:8001 ubuntu@<SERVER_IP>
echo.
echo SSH tunnel closed (exit code: %ERRORLEVEL%).
pause
```

浏览器打开 **<http://127.0.0.1:18001/ui/react/>**。关闭此窗口仅断开本地隧道，不影响云端 `systemd` 服务。

**不走 SSH 隧道的合规替代方案**：优先考虑 **Tailscale / WireGuard** 私有加密组网；若要公网域名 + HTTPS，必须先逐项满足 `docs/ops/deployment-security-checklist.md` 的 6 项硬前提，禁止裸开 `8001`。

---

## 16. 本机 Windows 启停与清理约定（实测记录）

- **`D:\SigForge\start.bat`** 已改为前台运行（移除触发 `launch_detached.py` 后台分离的 `-Open` 参数）：以后关闭窗口或按 `Ctrl+C` 即停掉本次启动的 Web/研究服务。
- **停掉 Windows 本机全部后台 SigForge 的完整清单**（仅靠 `start.bat` 或普通终端不够，实测存在管理员级计划任务与 NSSM 服务）：
  1. 计划任务（实测共 `31` 个，其中 `11` 个需**管理员 PowerShell** 才能 `Disable-ScheduledTask`）；
  2. NSSM Windows 系统服务 **`SigForgeService`**（默认 `Automatic`，自动重启 `:8000` `serve-trading:demo`），须在管理员 PowerShell 执行 `Stop-Service SigForgeService -Force; Set-Service SigForgeService -StartupType Disabled`。
- 2026-12-24 已复核本机 `31/31` 任务 `Disabled`、`SigForgeService` `Stopped/Disabled`、端口与 `python.exe` 全清零（数据与任务定义均完整保留）。

---

## 17. 日常运维、日志限额与重启验收

| 想做什么 | Ubuntu 命令 |
| --- | --- |
| 启动 / 停止 / 重启 | `sudo systemctl start\|stop\|restart sigforge-research sigforge-observation` |
| 状态 | `systemctl status sigforge-research sigforge-observation --no-pager` |
| 近期 / 实时日志 | `sudo journalctl -u sigforge-research -n 100 --no-pager` / `-f` |
| 健康接口 | `curl -i http://127.0.0.1:8001/health` |
| 监听端口 | `sudo ss -lntp \| grep -E ':(3101\|8001)\b'` |
| 磁盘 / 数据体积 | `df -h /` / `sudo du -sh /data/sigforge/research /data/sigforge/research/*` |
| 运行 Commit | `sudo -u sf -H git -C /opt/sigforge rev-parse HEAD` |
| 内存 / 换页 | `free -h` / `vmstat 1` |

可选限制 journald（影响整机）：

```bash
sudo mkdir -p /etc/systemd/journald.conf.d
sudo tee /etc/systemd/journald.conf.d/sigforge.conf >/dev/null <<'EOF'
[Journal]
SystemMaxUse=512M
MaxRetentionSec=14day
EOF
sudo systemctl restart systemd-journald
```

重启恢复验收：确认无活跃写入且已备份后执行 `sudo reboot`，重连后不手动 `start`，直接检查 `systemctl is-active sigforge-research sigforge-observation` 与 `/health`。完成后开展 24h / 72h 稳定性观察。

---

## 18. 备份、异机传输与隔离恢复演练

```bash
sudo systemctl stop sigforge-research sigforge-observation
sudo lsof +D /data/sigforge/research
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
ARCHIVE="/data/sigforge/backups/research-${STAMP}.tar.gz"
sudo bash -c 'umask 077; tar -czf "$1" -C /data/sigforge research' _ "$ARCHIVE"
sudo sha256sum "$ARCHIVE" | sudo tee "${ARCHIVE}.sha256" >/dev/null
sudo sha256sum -c "${ARCHIVE}.sha256"
sudo systemctl start sigforge-observation sigforge-research
```

异机备份到 Windows：

```bash
sudo install -m 600 -o "$(id -un)" -g "$(id -gn)" "$ARCHIVE" "$HOME/$(basename "$ARCHIVE")"
```

```powershell
scp -i "D:\your-key.pem" -o IdentitiesOnly=yes ubuntu@<SERVER_IP>:~/research-实际时间.tar.gz D:\
Get-FileHash D:\research-实际时间.tar.gz -Algorithm SHA256
```

隔离恢复演练：`mktemp -d /data/sigforge/backups/restore-test.XXXXXX` 解压并对 SQLite 跑只读 `PRAGMA integrity_check`，勿直接覆盖运行目录。

---

## 19. 后续版本更新与回滚

禁止自动 `git pull` 后直接重启。

```bash
sudo -u sf -H git -C /opt/sigforge fetch --prune origin
sudo -u sf -H git -C /opt/sigforge log HEAD..origin/main --oneline
sudo -u sf -H git -C /opt/sigforge rev-parse HEAD
```

维护窗口内：备份数据与 `.service` 文件 → 切换到经验收的新 Commit → 如有依赖/前端变更，重建 `.venv` / `frontend/dist` / 根目录 `npm ci` → `systemctl daemon-reload && systemctl restart sigforge-observation sigforge-research` → 冒烟校验。异常则立即回滚。

---

## 20. Demo 模拟交易（第二阶段，暂不执行）

先确保 2C4G 研究服务与观察服务长稳且余量充足，再独立评估 Demo 实例（独立用户、配置、数据、凭据，禁止读取 Mainnet 密钥，不动 Frozen Zone）。

---

## 21. 实踩故障排查总表（2026-12-23/24 沉淀）

| 报错 / 现象 | 根本原因 | 解决方案 |
| --- | --- | --- |
| `fatal: detected dubious ownership in repository at '/opt/sigforge'` | `/opt/sigforge` 外层是 `sf:sf`，内部 `.git` 等仍为 `ubuntu:ubuntu` | 回 `ubuntu` 执行 `sudo chown -R sf:sf /opt/sigforge`（勿用 `safe.directory` 绕过） |
| `fatal: not a git repository` | 在 `/home/ubuntu` 而不是 `/opt/sigforge` 执行 git | 先 `cd /opt/sigforge` |
| `ERROR: Repository not found.`（`ssh -T` 返回 `Hi IneffableGS/IntelliDiff!`） | Deploy Key 误绑其他仓库；GitHub 不允许同把密钥绑两仓 | 从误绑仓删掉，再以只读方式添加到 `IneffableGS/SigForge` |
| `less AGENTS.md` 显示 `This account is currently not available.` | `sf` shell 为 `/usr/sbin/nologin`，`lesspipe` 调 `$SHELL -c` 失败 | `SHELL=/bin/bash less AGENTS.md` 或 `cat AGENTS.md`（勿改 `nologin`） |
| `Permission denied: '/opt/sigforge-tools'` | `sf` 无权在 `/opt` 下建目录 | 管理员执行 `sudo install -d -m 750 -o sf -g sf /opt/sigforge-tools` |
| `sf is not in the sudoers file` / `[sudo] password for sf:` | 仍在 `sf` Shell 里跑 `sudo`（`sf` 无密码无 sudo） | 先 `exit` 回 `ubuntu` Shell |
| `ModuleNotFoundError: No module named 'scipy'` | 仅装 `.[api]`；`mount_frontend` 启动时无条件 import `scipy` | `uv pip install --python .venv/bin/python -e ".[api,campaign]"` |
| `Unit sigforge-research.service not loaded`（`reset-failed` 时） | `stop` 后 failed 状态已清空 | 无害，直接 `sudo systemctl start sigforge-research` |
| `npm error enoent spawn sh ENOENT` | 单引号里写 `export PATH='...:\$PATH'` 冲掉了系统 `PATH` | 改双引号内写 `export PATH="/opt/sigforge-tools/node-v24.13.0-linux-x64/bin:\$PATH"` |
| `Command '' not found` 跑 `"$PY" scripts/...` | 未进 `sf` Shell 或变量未定义 | 直接用 `sudo -u sf -H env ... /opt/sigforge/.venv/bin/python /opt/sigforge/scripts/...` |
| 双击 `.bat` 仍问密码 | `D:\your-key.pem` 残留显式 `Authenticated Users` / `Users` 权限 | `icacls /inheritance:r` + `/remove "NT AUTHORITY\Authenticated Users" "BUILTIN\Users"` |
| `/api/binance/account` 返回 `HTTP 401 Unauthorized` | SigForge 自身 `api/auth.py` 敏感 GET 鉴权拦截（未配 `SIGFORGE_API_KEY`） | `/etc/sigforge/research.env` 配随机 `SIGFORGE_API_KEY`；`curl` 带 `X-API-Key`；纯 SSH 隧道下按需注入 `VITE_SIGFORGE_API_KEY` |
| 带 `X-API-Key` 后报 `NETWORK_ERROR` / `URLError` 及 `universe refresh failed` | `config/sigforge.yaml` 残留 Windows 本机 `127.0.0.1:7890` 代理 | `research.env` 和 CLI 命令均置空 `HTTP_PROXY=`/`HTTPS_PROXY=` 并设 `NO_PROXY=*` |
| `L2 流动性热力图：UNAVAILABLE · 不可用` | 未启动 Node 观察服务 `server.ts`（`:3101`）且未配 `SIGFORGE_OBSERVATION_PORT=3101` | 根目录 `npm ci` + 配并启动 `sigforge-observation.service` + 写入 `SIGFORGE_OBSERVATION_PORT=3101` |
| `最新价 · 读取失败 -- UTC`（持仓量正常） | `/api/binance/tickers` 硬编码读 `/opt/sigforge/data/universe/binance_index20_v1.json`，缺失返回空 `{}` | 跑 `build_crypto_index.py` 并软链至 `/opt/sigforge/data/universe/binance_index20_v1.json` |
| `find: Failed to restore initial working directory: /home/ubuntu` | `sudo -u sf find` 从 `sf` 无权进入的 `/home/ubuntu` 启动 | 无害提示，不影响结果 |
| Windows 本机停不掉 `:8000`（自动重启） | NSSM 服务 `SigForgeService`（`Automatic`）及 11 个管理员级计划任务 | 管理员 PowerShell 执行 `Disable-ScheduledTask` + `Stop-Service SigForgeService -Force` + `Set-Service -StartupType Disabled` |
| OOM / 进程被杀 | 2C4G 突发内存超限 | `sudo journalctl -k --since '24 hours ago' \| grep -Ei 'oom\|killed process'` |

---

## 22. 最终验收清单（按事实填写）

| 验收项 | 结果 |
| --- | --- |
| `Ubuntu 24.04.4`、`x86_64`、2C/`3.6Gi`、`/` 可用 `46G` 已确认 | `VERIFIED` |
| 服务用户 `sf`（`/var/lib/sigforge`）及外层目录已建立 | `VERIFIED` |
| UTC/NTP 同步与已有 `5.9Gi` Swap 已确认 | `VERIFIED` |
| UFW 已启用（仅放行 `22/tcp`）且 Windows SSH 登录正常 | `VERIFIED` |
| `/opt/sigforge` 属主修复、`sf` Deploy Key 修正、拉取 `main` | `VERIFIED` |
| Python 3.11 `.venv`（`.[api,campaign]`，含 `scipy 1.17.1` / `statsmodels 0.15.0`）与前端构建 | `VERIFIED` |
| `/etc/sigforge/research.env` 覆盖 `7890` 代理 + `SIGFORGE_API_KEY` + Binance 只读连通（`HTTP 200`, `authenticated: true`） | `VERIFIED` |
| `D:\your-key.pem` ACL 收紧及 `D:\SigForge-cloud-connect.bat` 隧道（`:18001`） | `VERIFIED` |
| Windows 本机 `SigForgeService` 与 `31/31` 计划任务全部停用禁用 | `VERIFIED` |
| `sigforge-observation.service`（`:3101`）及 L2 热力图恢复实时数据 | `VERIFIED`（连续运行 >42h，`NRestarts=0`，`BTCUSDT` 实时盘口 `LIVE`） |
| `binance_index20_v1.json` 软链及工作台最新价/行情源时间恢复 | `VERIFIED`（48 个月合同 `2026-12`，默认 `/api/binance/tickers` `count=10, missing=[]`，零重启生效） |
| `sync_active_klines.py` 增量同步 + `isolate_active_klines_holdout.py` 无损剥离 + `sync_forward_aux.py` + `systemd timer` | `VERIFIED`（`active_klines` 主库已无损剥离 `3,452,988` 条 `2026-12-01..22` K 线至 `active_klines_holdout`，主库 `max_ts_utc=2026-11-30`、零 `>=2026-12-01` 行；Holdout 连续覆盖 `2026-12-01..24`；复跑 `fetched=0, known_missing=7, err=0` 幂等） |
| 五周期覆盖与质量清单 `coverage_quality_manifest.json` | `VERIFIED`（SHA256 `08b95f7b...`；102 vs 100 为 `CCUSDT`/`LAYERUSDT`；7 缺口全为 2019 预 Data Vision 期；主库 `files_post_2026_12_01_in_main=0`；因果重采样 `pass=true`） |
| 固定 20 币 CS-MAPT 研究数据迁移 + `pyarrow 27.0.0` + 三策略 334d/370d 零收益预检 | `VERIFIED`（`minutes_v1` 340/340、`funding_v1` 20/20 与 5/5 清单 SHA256 全匹配；334d/370d 峰值内存 479/514 MB；3 处资金费缺口与代理事件 1:1 核验通过；真实试次 `0`；待所有者签署 Linux L2 合同） |
| 前端去内嵌 `VITE_SIGFORGE_API_KEY`（改用 `Header` 会话密钥 `sessionStorage`）与安全加固 | `VERIFIED_LOCAL_BUILD`（本地构建 `VITE_SIGFORGE_API_KEY_HITS=0`、`i18n` 12/12 通过；云端切换与可选 Token 轮换待所有者维护窗确认） |
| 停用默认 `nginx`（释放 `:80`）与 SSH 加固（`PermitRootLogin no`）及清理 `.venv.py312.bak` | `VERIFIED`（`:80` 关闭，`ubuntu` 公钥新会话与隧道验证通过，回收 627 MB） |
| 轻量一致性在线备份（`sigforge-backup.timer`）、隔离恢复演练与异机冷备至 Windows | `VERIFIED`（`10.724 MB`，13/13 SQLite `ok`，21/21 清单匹配；已拉回 `D:\SigForge-archive\cloud-backups-20261225\`，SHA256 `MATCH` 且收紧 NTFS ACL） |
| 腾讯云网页控制台防火墙规则与月流量包复核 | `NOT_RUN`（需所有者登录网页控制台复核） |
| 服务器主动重启自动恢复验收 / 72h 长稳验证 | `NOT_RUN`（未主动重启服务器；常驻服务已自然稳跑 46h+，未满 72h） |
| 真实 L2 策略收益回测执行 | `BLOCKED_AWAITING_OWNER_SIGNATURE`（待所有者以 `/etc/sigforge-owner/owner_signing.key` 签署 Linux L2 合同并确认 3 套 334 天规格） |
| Demo 独立部署验收（第二阶段） | `NOT_RUN` |
| Mainnet 实盘资格 | 本次不授权 |

---

## 23. 官方参考链接

- 腾讯云轻量应用服务器控制台：<https://console.cloud.tencent.com/lighthouse/instance/index>
- 腾讯云轻量应用服务器基本概念：<https://cloud.tencent.com/document/product/1207/79254>
- 腾讯云实例防火墙：<https://cloud.tencent.com/document/product/1207/44577/>
- GitHub SSH 主机指纹：<https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/githubs-ssh-key-fingerprints>
- uv Python 管理：<https://docs.astral.sh/uv/guides/install-python/>
- Node.js 官方下载：<https://nodejs.org/en/download>
- SQLite Online Backup API：<https://sqlite.org/backup.html>
- SigForge 仓库：<https://github.com/IneffableGS/SigForge>
