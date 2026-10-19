# Baseline

- branch=master，HEAD=9d9eea3；modified 12（他轮工作）+ untracked（VS-01A/B/C/D、VS-02A、11-vs02b 新建）。
- Frozen paths：开工 ZERO-DIFF，收工复验。
- 11-vs02b/ 开工前不存在（Test-Path False），12 文件为本轮新建。
- Gap re-check（§3）：G1/G2/G3 与 VS-02A 一致；Candidate/Package/Certification/Authority producers 无需重实现（复用）；发现 working-tree 有他轮 hg13/evaluator 修改——本轮只读消费其当前行为，不触碰这些文件。
