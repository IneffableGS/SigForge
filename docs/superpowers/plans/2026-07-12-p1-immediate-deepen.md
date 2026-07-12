# P1 立刻做加深版（1–7）实施计划

> **For agentic workers:** 按任务顺序实现；每项独立测试。

**Goal:** 落地 Council 自动加权、Factor GP ingest、ML 对照、Ollama、paper-live gap、监管/社交 Producer、文档收口。

**Architecture:** L7 反馈闭环 → L2 研究工具 → L1 数据加深 → 统一 LLM 工厂；配置默认偏运营但 `min_trades=10` 门禁。

**Tech Stack:** Python 3.11+, pytest, gplearn, openai/anthropic SDK, requests

---

## 实施顺序

1. Council 权重 + weights-status
2. paper compare-live
3. Factor ingest
4. forecast train-bootstrap + compare-heuristic
5. LLM factory + 接线
6. 监管标签 + CryptoPanic
7. 文档收口
