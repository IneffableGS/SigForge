# 第二/三条线：Replay Authority + ResearchRun

## Replay（§6）

1. Authority：L1 ReplayManifest（`contracts/l1_replay_manifest.py`），绑定 dataset byte/logical identity + provider + normalization + clock + state。
2. 绑定：`dataset_ref` + 本地 `replay_source` 路径；永不重新联网获取。
3. Deterministic：同一 dataset → 同一 replay input（byte identity 保证）。
4. 未发现把 ResearchRequirement 当 replay identity 的实现；L1/L2 语义（L1 持 replay authority，L2 只做 ResearchRun→Manifest binding）未被违反。

## ResearchRun（§7）

- Contract：`contracts/research_run.py`；Builder：`application/hg13_research_run_builder.py`（`build_research_run`/`build_canonical_research_run`，ResearchRunRequest 声明 dataset/hypothesis/fills/legs/window）；Store：`application/research_run_store.py`；identity/provenance/dataset+replay binding：有。
- Q1：真实 dataset 能否建 Run——函数级 YES（输入均为真实 artifact 类型），生产调用级 NO（src 内调用者仅 builder 自身/tests）。
- Q2：绑定 ReplayManifest + DatasetIdentity + research config——YES（Request/Result 结构）。
- Q3/Q4：producer = PARTIAL（capable 但无生产调用；用真实 Binance historical data 可运行，但没人调用）。
