# 11 — Research Data & Replay

> VERIFIED_AT_HEAD · HEAD `6068a87`

## 数据四态（§4.1）

- REAL DATA：CcxtOHLCVSource 现网 klines（公开，无 auth）、bookticker 采集、mainnet 行情。
- REPLAY DATA：ReplayManifest 绑定的本地 artifact（永不重新联网）。
- DERIVED DATA：forecast 输出、AlphaEvidence 统计量（Research 统计面）。
- FIXTURE：tests/ 内（与生产隔离；只许在测试存在）。

## 关键 contracts

- DatasetIdentity（byte+logical，`dataset_identity.py`）+ kinds/state/truth（L1 CLOSED）。
- DatasetTruth = 纯引用聚合，不 mint identity（`l1_dataset_truth.py`）。
- ReplayManifest（`l1_replay_manifest.py`）：replay 源必须本地；L1 持 authority，L2 只做 Run→Manifest binding。
- Provider identity、clock ≤1.0s NTP、eligibility（L1 CLOSED）。

## 为什么 Research 不直连实时（§5）

实时不可复现。Replay 保证同一 dataset → 同一 input → 可审计重跑；
可重生成的是 measurement artifact，不可重 mint 的是 identity（fingerprint 绑定 bytes）。
