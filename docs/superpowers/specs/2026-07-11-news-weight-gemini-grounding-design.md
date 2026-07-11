# Analyze 附带新闻权重 + Gemini Grounding 按币搜网

**日期:** 2026-07-11  
**状态:** 已批准（用户确认：两者都要；实时后端选 Gemini grounding；不要 deep search）  
**前置:** `2026-07-11-cli-ux-agent-plugin-design.md`

---

## 1. 目标

1. **分析路径：** 指定币种 `analyze`/`trade` 时附带新闻摘要，新闻进入 L3→L4 sentiment 权重；**不**每次调用 grounding。  
2. **独立命令：** `sig-forge news <SYMBOL>` 用 **Gemini + Google Search grounding** 按币实时搜网并摘要。  
3. **不做：** deep search、全市场 cron/watch 刷新闻、用搜网替换 L5。

---

## 2. A — 分析时新闻（RSS / digest）

| 项 | 决策 |
|----|------|
| 插件 | 默认 `research.plugins: [hybrid, news_digest]`（`news_digest` 不在 hybrid 冲突集） |
| 权重 | `_merge` 按 confidence 加权；news_digest 贡献 sentiment + key_events |
| SentimentAgent | 强化：有新闻事件时提高 evidence；若 snapshot metadata 有 `news_intelligence`，将 `news_signal` 混入 score（需 orchestrator 传 snapshot 或写入 Research） |
| 报告 | `IntelligenceSection` 增加 `news_digest` / `news_headlines`；renderer 情报层展示「新闻摘要」 |

**Research 扩展（轻量）：** 可选字段 `news_signal: float | None`、`news_headline_count: int`，由 engine 从 snapshot.metadata / news_digest partial 填充。

---

## 3. B — `sig-forge news`

```
sig-forge news BTC/USDT [--push] [--json]
```

- 模块：`src/sigforge/intelligence/gemini_grounding.py`  
- SDK：`google-genai`，`Tool(google_search=GoogleSearch())`  
- 模型默认：`gemini-2.5-flash`（可配置）  
- Key：`GOOGLE_API_KEY`  
- 无 key / 依赖缺失：明确错误，不静默空跑  

配置：

```yaml
news_search:
  enabled: true
  provider: gemini_grounding
  model_id: gemini-2.5-flash
```

可选依赖：`pip install sigforge[news-search]` → `google-genai`

---

## 4. 非目标

- Perplexity / deep search（接口可留 provider 字段，首版仅 gemini_grounding）  
- analyze 内自动 grounding  
- watch 定时全市场 digest  

---

## 5. 验收

- [ ] `analyze` 报告情报层含新闻摘要；`research.plugins` 含 news_digest  
- [ ] sentiment / 合议受新闻分数影响（单元测试可测 SentimentAgent）  
- [ ] `sig-forge news BTC/USDT` 在有 GOOGLE_API_KEY + google-genai 时可跑；无 key 失败信息清晰  
- [ ] 无 deep search 代码路径  
