> `DRAFT — NOT APPROVED — PHASE 1 AUDIT OUTPUT`

# Phase 2 Implementation Plan

## 批次 1(签署后立即,可并行)

| 任务 | 前置 | 交付 | 验收 |
|---|---|---|---|
| DEV-09 真实数据流 | HD-07/08 签署 | 真实 Market/Risk→coordinator | 真实合同整合测试 |
| DEV-12 D8 接线完善 | HD-04b/c/d 裁决 | D8 全谓词消费 | D8 八项测试 |
| E2 total 接口 | P0-3 | fetch_total_balance_usdt | fake/binance 分离测试 |
| DEV-00 CI 修复 | HD-01..04a | 失败簇归因 | 同 SHA CI |

## 批次 2

| 任务 | 前置 | 验收 |
|---|---|---|
| DEV-09 生产级正向 | ≥50 样本真实研究证据 | 真实引擎→persist→read-back |
| DEV-13 隔离仿真 | HD-15 | G-09 运行时证据 |
| DEV-16 G-20 verifier | HD-10 | G-20 证据链 |

## 批次 3

| 任务 | 前置 | 验收 |
|---|---|---|
| SP-A1 研究链 | HD-06 | G-03/04 真实证据 |
| DEV-14..15 venue | venue 授权 | G-10/11/17 证据 |

## 阶段门

每批次:定向测试+回归+Frozen Zone 核验;fail-closed 破坏→停止;Gate 依自身证据关闭;production caller/真实交易=独立授权。
