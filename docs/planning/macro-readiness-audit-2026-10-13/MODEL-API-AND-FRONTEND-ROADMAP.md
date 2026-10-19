> `DRAFT — NOT APPROVED — PHASE 1 AUDIT OUTPUT`

# Model, API and Frontend Roadmap — 2026-10-13

## 模型(Kronos/TimesFM-3/Jev)

- **当前判定:缺少可靠研究数据与实验基础**——无真实研究运行、无 baseline、无实验跟踪;
- **接入位置:模型输出仅进入 Research/Evidence 平面**(prediction/feature),经既有 Qualification 链验证,**永不直接获得交易授权**(Constitution 硬边界 1 + Forbidden Shortcuts #1/#5);
- **绑定要求:** model_version/feature_version 已在 StrategyCandidate/StrategyDecision 契约中;实验配置须进 Dataset/Run identity 体系;
- **顺序:** ① HD-06 真实 slice + baseline(先行);② 实验跟踪框架;③ 模型适配器(DEV-23,HD-17);
- **防止越权:** 模型输出 = Research 输入,经 Certification→Authority 链后才有资格影响决策;Forbidden Shortcuts #1/#5/#13 兜底;
- **禁止:** 下载/推理/训练(未授权)。

## API(最小只读 lifecycle/status)

- 现状:FastAPI 路由存在(partial,HD-16 未决);
- **最小集:** GET /lifecycle/{entity}/{id}(返回 canonical 身份/状态/provenance/阻塞原因);GET /decisions/{id};GET /gate-status;
- **合同要求:** OpenAPI schema 测试;UNKNOWN/empty/stale/partial/blocked/failed 六态显式表达(禁止默认值伪装);身份+provenance 必含;
- **顺序:** ① read DTO 设计(DEV-22 可先行);② HD-16 签署;③ 实现+合同测试;
- **禁止:** 写端点、mock 数据冒充权威、越权查询。

## 前端

- 现状:静态 UI 存在(partial);
- **最小:** 只读状态页(生命周期时间线 + 六态表达 + provenance 展示);
- **框架判定:不需要大型框架**——现有静态 UI + 最小状态页即可;等业务能力(DEV-22 合同)稳定后再评估;
- **先做:** lifecycle/status 只读页;**等待:** 交易/研究触发页(永不)。
