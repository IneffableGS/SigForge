# GitHub Sync — Pre-Publication Audit (STOP: review required)

> **Type:** Read-only pre-publication audit. **No commit, no push, no staging executed.**
> **Date (UTC):** 2026-09-25 · **HEAD:** `e458222b53bb6f26913bd720153457ba437afb7e` · branch `master`
> **Remote:** `origin git@github.com:IneffableGS/SigForge.git` · ahead 3 / behind 0

## 1. Baseline

```text
FACT staged 0 · unstaged (tracked modified) 51 · untracked (-uall) 377 · deleted 0
FACT untracked 总体积 4.51 MB，无单文件 > 2 MB
FACT Frozen Zone diff = 0（frozen_paths 全覆盖检查；本轮允许提交既有 FZ dirty，但无既有 FZ 变更）
FACT REAL_TRADING_ELIGIBLE = FALSE · production registry = [] · NO COMMIT / NO PUSH（本审计未执行任何写操作）
```

## 2. 候选构成（untracked 377 + modified 51）

```text
FACT untracked 按顶层目录：docs 259 · src 51 · tests 46 · scripts 16 · 根目录 3（ARCHITECTURE_DISCOVERY_REPORT.md /
     ARCHITECTURE_SIMPLIFICATION_DECISION.md / global-packages.txt）· .codex 2
FACT modified 51：src/sigforge（application/contracts/cli/experiments/governance/layer1..layer2/persistence）·
     tests（含 governance）· config（governance.yaml / research 配置）· docs（governance/audits/ops）
```

## 3. `.gitignore` 检查（回答“哪些被忽略、是否漏掉开发成果”）

```text
FACT 已被忽略（不在候选内）：.env · .venv/ · .venv312/ · .scratch/ · *.db（liquidation_rollup.db / not_a_panel.db）·
     tradesv3.sqlite* · .pytest_cache · __pycache__ · .ruff_cache · report/ · .coverage · htmlcov/ ·
     .superpowers/sdd/*.diff · .superpowers/sdd/task-*-{brief,report}.md · freqtrade 本地配置
FACT **未被忽略**（会被 git add -A 纳入，需人工裁定）：.codex/config.toml · .codex/hooks.json ·
     .claude/CLAUDE.md · .claude/settings.json
FACT 无“重要开发成果”被 .gitignore 排除：全部 377 个 untracked 对 git 可见（docs/src/tests/scripts 均可见）
```

## 4. Secret scan（repository 范围，未打印任何取值）

```text
FACT config/integrations.yaml：自述 "safe to commit (no secret values)"，凭据一律以 env_var resolver 引用，
     无字面密钥（key/secret 行均为环境变量名）⇒ 可提交
FACT .env.example：所有密钥字段为空模板（BINANCE_*/OPENAI_*/… = 空）⇒ 可提交
FACT .env：被 .gitignore 第 1 行排除 ✔（真实凭据不会进入 commit）
FACT 高熵/令牌模式文件名级扫描（AKIA / BEGIN PRIVATE KEY / bearer / sk-）命中 2 个文件：
   · tests/test_credential_isolation_verify.py —— 5 个 `sk-li…`（len 24，形如测试夹具）⇒ 疑似测试用假值，需确认
   · docs/research/rcs-15a/docs_corpus.json —— 5 个命中：1 个 `sk-X3…`（len 62）+ 4 个 `sk-mu…`（len 30）
     （TypeSafe 官方文档爬取语料）⇒ **REVIEW REQUIRED：需确认是文档示例而非真实密钥**
⇒ 按指令 §7：STOP — SECRET REVIEW REQUIRED（未自动上传）
```

## 5. 分类结论

```text
INCLUDE（353 个明确开发成果）：docs/**（259）· src/**（51）· tests/**（46）· scripts/**（16）·
    根目录 3 个报告/清单 · 以及 51 个 tracked modified（含既有 Frozen Zone 之外的开发改动）
EXCLUDE（已由 .gitignore 保证）：.env · .venv* · .scratch/ · *.db · tradesv3.sqlite* · 缓存目录 · report/
REVIEW REQUIRED（4 项，需人工决定）：
  R1 .codex/config.toml + .codex/hooks.json（本机 Codex 工具配置，非 SigForge 源码）
  R2 .claude/CLAUDE.md + .claude/settings.json（本机 agent 配置）
  R3 docs/research/rcs-15a/docs_corpus.json 的 `sk-X3…`(len 62) —— 是否文档示例
  R4 tests/test_credential_isolation_verify.py 的 `sk-li…`(len 24) —— 是否测试假值
```

## 6. 未执行（等待人工裁定）

```text
FACT 未执行 git add / commit / push；未修改 .gitignore；未删除或覆盖任何文件；
     未修改 Frozen Zone / REAL_TRADING_ELIGIBLE / registry；HEAD 保持 e458222b…
下一步（Human 裁定 R1–R4 后即执行）：rtk git add -A → rtk git diff --cached --stat/--check →
     单个 snapshot commit（feat: converge SigForge research and measurement mainline）→
     rtk git push origin master（非 force）→ 校验 LOCAL HEAD == ORIGIN HEAD
```
