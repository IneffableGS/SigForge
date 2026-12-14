# HG-RC2-AUTONOMOUS-1214-FZ — Demo/Mainnet 自主预授权 Frozen Zone 接线决定

- **Decision ID**: `HG-RC2-AUTONOMOUS-1214-FZ` (对应 RC.2 交付报告 `HG-3`)
- **Approved By**: Owner (`IneffableGS`) on `2026-12-14` (`批准HG-1、HG-3、HG-4，跳过HG-2。`)
- **Authorized Frozen Zone Paths (minimal, additive, fail-closed)**:
  1. `src/sigforge/application/live_preflight.py` — 新增可选 `preauth_mandate` / `preauth_store` 校验参数（默认 `None`，零行为回归）。
  2. `src/sigforge/layer5_execution/approval_policy.py` — 新增可选 `preauthorized: bool = False` 参数（默认 `False`，`auto_confirm_modes` 配置本身仍无法绕过 `testnet`/`live` HITL）。
  3. `src/sigforge/layer5_execution/pipeline.py` — 新增可选 `preauth_evaluator` 依赖注入（默认 `None`，无新增反向 import 边，保持 `import_cycle_ceiling <= 3`）；实盘 `live` 模式下即使命中预授权仍强制执行 ADR-0515 I6 跨状态不变量守卫。
- **Explicitly Unchanged / Protected**:
  - `config/small_live/`、`config/soak_demo/`、`src/sigforge/core/config/binance_env.py`、`src/sigforge/core/secrets/` 全部零改动。
  - `S1`、`S2`、`S4` 策略身份、参数、运行入口与 `2026-11-05-experimental-live-unattended-scope.json` 全部零改动。
  - `EXPERIMENT0_REAL_EXECUTION_ENABLED` 保持 `False`；不建立第二套 OMS 或平行权威链；未签发激活实盘资金委托前不产生任何真实订单。
