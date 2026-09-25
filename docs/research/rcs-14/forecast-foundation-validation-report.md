# RCS-14 — Forecast Foundation Validation Report

- Date (UTC): 2026-09-25
- HEAD: `e458222b…`(master, ahead 3;worktree 270 = 49 mod / 221 untracked 既有;本轮唯一写入 = 本报告)
- 性质:READ-ONLY 审计;零 Run/零采集/零 LOCK/零 Candidate;NO COMMIT/PUSH
- 结论:**STATE B — FORECAST FOUNDATION = CONDITIONAL**

## 1. Baseline / 2. RCS-12 Closure(FACT)

```text
RCS-12 = COMPLETED;RESEARCH_RESULT = FAIL(OOS mean net -11.82bps;p=0.7255;
replication 0/3;IS/OOS 方向反转)→ H-OI-CASCADE-8H frozen construction = CLOSED。
本 Sprint 不改变 closure / certification plane / 不产生新 ResearchResult。
```

## 3. Current layer2_forecast Architecture(源码级)

```text
文件:
  models/timesfm_runtime.py(102 行)— build_raw_forecast_from_timesfm:
    RawForecast 生成器;vol=20bar 收益波动;direction_prob 启发式
  training/timesfm_inference.py(171 行)— runtime 单例:
    DEFAULT_TIMESFM_REPO = google/timesfm-2.5-200m-pytorch
    2.5 路径:TimesFM_2p5_200M_torch.from_pretrained + compile(ForecastConfig
      max_context=1024, max_horizon=256, normalize_inputs=True,
      use_continuous_quantile_head=True, force_flip_invariance=True,
      infer_is_positive=True, fix_quantile_crossing=True)
    legacy 2.0 路径:TimesFm(context 512, horizon_len, freq=[0])
  training/timesfm_inference.timesfm_forecast_closes(closes,horizon):
    输入 = closes[-1024:](float32 价格水平,非收益)
    输出 = forecast_path(逐 bar 点预测)
    forecast_return = (path[-1]-last)/last(路径终点收益,非累计均值)
  schema.py RawForecast:forecast_price/forecast_return/confidence/volatility/
    risk_score/trend(up|down|flat)/horizon/model_id/details/forecast_path/
    direction_prob/quantiles
  application/adapters/forecast_to_prediction.py:trend → PredictionDirection
    LONG/SHORT/NEUTRAL 映射 + expected_drawdown(quantiles)
  application 层调用:decision_pipeline.py 与 trade_service.py 调用
    forecast_to_prediction(FACT)
```

## 4. TimesFM-2.5 actual implementation(逐问回答)

```text
model_id/checkpoint = google/timesfm-2.5-200m-pytorch(HF)
library version     = SDK 按类名 TimesFM_2p5_200M_torch 分派;pip timesfm==2.0.2
                      为官方声明可载 2.0/2.5 的包(README)
runtime             = 单例 _TimesFmRuntime;device 未显式指定(2.5 torch 默认)
context             = max_context 1024(输入取 closes[-1024:])
horizon             = 调用方传入(compile 上限 256);语义 = 未来 N 个输入 bar
frequency           = 隐含 = 输入序列自身 cadence(2.5 torch 路径无 freq token;
                      legacy 路径 freq=[0]=高频)
input schema        = 单变量 close 价格序列(无 funding/OI 通道)
output schema       = point path + quantile head(quantile 配置开启)
RawForecast 生成    = build_raw_forecast_from_timesfm(**零调用者 = 死代码,TOOL-ONLY)
direction_prob      = 0.5 + tanh(forecast_return/(4·vol))·0.45 clamp[0.05,0.95]
                      → 启发式 direction score,非 calibrated probability
look-ahead 风险     = 模型调用本身无未来泄漏;泄漏风险在调用方输入构造
timesfm 包          = 本环境已安装(两个解释器均有),含 2p5 类 → checkpoint 可定位可加载
```

## 5-7. TimesFM-3 official facts + license(model card + config.json 实取)

```text
checkpoint   = google/timesfm-3.0-pytorch(HF,200 响应)
license      = license: other / timesfm-non-commercial-license-v1.0
               → 商业/生产使用被官方明确禁止(HF model card + README 双源)
architecture = Stacked Mixing Transformer + Variate Attention + CPM Iterative RevIN
patches      = input 32 / output 64;quantiles 0.1..0.9(median idx 4)
config.json  = max_variates 32(多变量)、use_variate_attention、use_rope_seq、
               causal_attention、deterministic: true、linear detrending、stitching
precise context/horizon 上限 = UNKNOWN(model card/config 未给出 max 长度;
               不得以 2.5 的 1024/256 外推)
multivariate ≠ multi-asset:32 variates = 单 symbol 多通道(BTC OHLCV+funding+OI
               可行);BTC+ETH+SOL 联合预测是另一语义,官方未定义
covariates   = 模型 API 支持 past-only/past-and-future;research 合法性取决于
               future covariate 在 entry 前是否真实已知(模型能力 ≠ 信息可得性)
```

## 8-9. Crypto input compatibility + Forecast PT audit

```text
OHLCV(1h)     = ADAPTABLE(2.5 现路径即此)
funding(8h)   = REQUIRES_TRANSFORMATION(对齐 8h 边界;2.5 单变量不可直接入)
OI(5min→8h)   = REQUIRES_TRANSFORMATION(同上;3.0 covariate 通道)
BBO/Liquidation/News = UNKNOWN
irregular sampling/missingness/venue 时区 = 全部需 normalization 契约(未建)
PT 事实(沿用 RCS-10):CHD received_time = collector clock(批次级,保守方向);
  Binance klines/funding 的 availability = 官方归档/REST 发布(bounded)
Forecast PT Contract(证据支持版):
  T_exchange <= T_available(received/official-archive)
  <= T_forecast_created <= T_entry
  Binance Vision/REST:available ≈ exchange/bucket close(官方一手,近似等号);
  CHD:T_available = received_time(保守,滞后中位 41.2h)
输入窗口审计规则:任何 input 行必须 availability <= as_of;
  exchange_ts<=as_of 但 received_time>as_of 的数据 = LOOK-AHEAD,FAIL
  (对 CHD 源尤其关键;Binance 官方源近似无此问题)
```

## 10-14. Horizon / Frequency / Covariates / Multivariate / ForecastArtifact gap

```text
horizon 契约:2.5 = 未来 N 个输入 bar(caller 定);"256 hours" 外推 = 禁止;
frequency:2.5 隐含输入 cadence;8h 需以 1h 网格或 8h 重采样(本 Sprint 不实施)
multivariate:single-symbol 多通道 ≠ multi-asset;32 variates 上限(3.0 config)
ForecastArtifact gap analysis(vs RawForecast 现状):
  已有:forecast_return/forecast_path/horizon/model_id/quantiles(配置级)/direction_prob
  缺失:as_of/data_availability_timestamp/symbol/venue/input_fingerprint/
        forecast_fingerprint/model_version/created_at
  冲突:forecast_price/risk_score/trend = 隐含交易语义(LEGACY/ADAPTER BOUNDARY GAP;
        trend→LONG/SHORT 映射已接入 decision_pipeline 与 trade_service —— 既有
        生产路径中已存在 forecast→方向 的遗留桥,风险记录,本 Sprint 不修改)
  model binding:RawForecast.model_id 为字符串,无版本/checkpoint 绑定 → 需增
```

## 15-18. Model binding / Input fingerprint / Forecast fingerprint / Replay

```text
model binding   = 需新增(model_id+version+checkpoint hash);现状无
input fingerprint = 需新增(输入窗口行级 sha256 + availability 边界)
forecast fingerprint = 需新增(canonical artifact 序列化)
replay/determinism = 2.5 torch 路径:compile 配置无显式 deterministic 标志;
  3.0 config 明示 deterministic:true(2.5 = UNKNOWN,需实证)
  实证 replay 测试未执行(属 RUN 性质,本 Sprint 只读)
死代码:build_raw_forecast_from_timesfm 零调用者(TOOL_ONLY)
遗留缺口:forecast_to_prediction(trend→LONG/SHORT)已接入
  decision_pipeline 与 trade_service —— 现有生产路径存在 forecast→方向桥,
  其模型(data/models sklearn,方向准确率 0.0/brier≈1.0/calibrated=false)
  为退化工件 —— 记录 LEGACY 风险,不修改
```

## 19-23. OOS immutability / Research-Production separation / Jev boundary / Qualification authority / Failure modes

```text
OOS immutability:Forecast 模型/版本一旦进入某 Research Unit 的 OOS 评估,
  不得回改(RCS-13 Evidence PT Contract 延续)
Research/Production separation:Forecast 只允许出现于 Research/Evidence 链;
  Jev/Decision 层禁止出现于 StrategyDecision/TradeIntent 生成路径(除非未来
  经 Certification 全流程)
Jev boundary:仓库零证据;进入前必须提供 spec + determinism 契约(UNKNOWN)
Qualification authority:22bps/n>=50/net>0 plane 零修改
Failure modes:license 违规(3.0 生产)、forecast look-ahead(availability 混用)、
  direction_prob 误读为 calibrated probability、模型版本漂移、legacy adapter 桥
```

## 24. Verification

```text
源码审计:timesfm_inference.py/timesfm_runtime.py/schema.py/forecast_to_prediction.py 逐行
包检查:timesfm 已安装(双解释器),TimesFM_2p5_200M_torch 可用
官方一手:GitHub README(master)+ HF model card + config.json(2026-09-25 fetch)
零代码修改;零模型执行;无 side effect(仅只读 HTTP 与本地读)
测试:无 forecast 专属 canonical tests → NOT RUN(无行为变更)
```

## 25. Human Decision(遗留)

```text
D1' ForecastArtifact canonicalization(补 as_of/availability/fingerprints/
    model_version;隔离 legacy 交易语义字段)
D1'' 模型策略:3.0(research-only)与 <=2.5(production-compatible)分层正式化
D2  Jev spec 提供(UNKNOWN → 无法验证)
D3  legacy forecast→LONG/SHORT adapter 桥在 decision_pipeline/trade_service 的处置
```

## 26. RCS-15 prerequisites

```text
1. D1'/D1'' Human 决策;
2. ForecastArtifact 契约冻结(字段级);
3. Jev spec(HUMAN 提供);
4. 一次受控 forecast replay 实证(确定性验证,属 RUN 性质,需授权);
5. IS-OI 3symbol 数据已具备作为 covariate 输入的事实基础(2025-07→cutoff)。
```
