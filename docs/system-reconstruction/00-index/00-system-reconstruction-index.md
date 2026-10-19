# SigForge System Reconstruction — Master Index

> Baseline: branch=master, HEAD=9d9eea3 feat(certification): enforce canonical economic binding at entry.
> 工作区状态：ahead origin/master 1 commit；modified 11；untracked 19；staged 0；Frozen Zone ZERO-DIFF。
> 方法：READ-ONLY / ZERO-WRITE（除本目录外未修改任何业务代码/测试/配置/治理结论）。

## 1. System Purpose

- `01-system/01-system-purpose-and-goal.md`：一页纸（必读）。

## 2. Canonical Mainline

- 主线：Research -> Evidence -> Qualification -> Candidate -> EvidencePackage
  -> CertificationDecision -> Authority -> StrategyDefinition/Version
  -> StrategyDecision -> Authorization -> TradeIntent(C06) -> C07 -> C08
  -> Policy/Risk/HITL -> OMS -> Binance -> ExecutionTruth -> EconomicSample -> Evaluation。
- 逐段验证见 `02-architecture/01-layer-map.md` 与 `04-data-flow/01-end-to-end-flow.md`。

## 3. Architecture

- `02-architecture/01-layer-map.md`：L0/L1/Research/Qualification/Candidate/Certification/Authority/Decision/Execution/Economic/Evaluation 分层 + Owner/Producer/Consumer/Identity/Provenance/Runtime 状态。

## 4. Domain Model

- 核心域：ResearchRun / EvidenceIdentityV1 / QualificationResult / Candidate / EvidencePackage / CanonicalEconomicBinding / CertificationDecision / ProductionStrategyAuthority / StrategyDefinition / StrategyDecision / TradeIntent / EconomicSample。详见 architecture 文件第 3 节。

## 5. Data Flow

- `04-data-flow/01-end-to-end-flow.md`：Research->Production 与 MarketData->EconomicTruth 双链 + 每个节点 caller/输入输出/canonical 与否/fail-closed/绕过路径。

## 6. Runtime Flow

- `05-runtime/01-runtime-entrypoints.md`：C06/C07/C08 + OMS + serve/serve-trading/analyze/trade 入口 + offline foundation assembly 止于 StrategyDecision 的事实。

## 7. Governance

- `06-governance/01-human-gates.md`：STOP-7 / HG-D-1 / HG-C1-1 / HG-C1-0 / D-1 / DEC-CERTAUTH Sec10 / HG-P0-5 / production authorization 状态表（CLOSED 但 implementation NOT AUTHORIZED 居多）。

## 8. Current State

- `07-current-state/01-current-state.md`：GREEN/YELLOW/RED/GRAY/BLACK 事实地图。

## 9. Critical Gaps

- `08-gaps/01-critical-gaps.md`：Top10（P0-P2）+ Critical/Structural/ Debt/Legacy 分类。

## 10. Development Roadmap

- `09-roadmap/01-development-strategy.md`：Phase0-8 + Route A/B/C + 最短闭环 + 工程单位建议（Vertical Slice，而非 Gate 颗粒）。

## 11. Evidence Index

- `10-evidence/01-evidence-index.md`：命令日志 + file/line/symbol/caller/test/commit/governance 证据链。
