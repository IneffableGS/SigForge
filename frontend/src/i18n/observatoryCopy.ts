/**
 * Bilingual UI copy catalog for PIT Data Observatory, Research Evidence Lineage,
 * Portfolio Risk Observatory, System Home posture, and Live Market Observatory enhancements.
 */
import type { Locale } from './index';

export interface ObservatoryCopy {
  pit: {
    title: string;
    lede: string;
    readOnlyBadge: string;
    l2NeqL3Badge: string;
    loadError: string;
    hostMode: string;
    snapshots: string;
    distinctDelisted: string;
    meanFixed20Overlap: string;
    sealedSnapshot: string;
    sealedSnapshotNote: string;
    wbPitChain: string;
    wbPitChainNote: string;
    tabEvolution: string;
    tabBump: string;
    tabLifecycle: string;
    tabQuality: string;
    tabReadiness: string;
    evoTitle: string;
    evoMetaFallback: string;
    noSnapshots: string;
    pause: string;
    playHistory: string;
    overlapFixed20: string;
    entered: string;
    exited: string;
    innerRing: string;
    outerRing: string;
    snapshotAt: string;
    delistedInPool: string;
    enteredThisPeriod: string;
    exitedThisPeriod: string;
    selectedAssetTrack: string;
    bumpTitle: string;
    bumpMeta: string;
    bumpBadge: string;
    bumpEmpty: string;
    reuseTitle: string;
    reuseMeta: string;
    gapsTitle: string;
    gapsMeta: string;
    lifeTableTitle: string;
    sourcePrefix: string;
    allLifecycleStates: string;
    colSymbol: string;
    colAssetClass: string;
    colLifecycle: string;
    colConfidence: string;
    colFirstLast: string;
    colMigration: string;
    markTitle: string;
    versionTitle: string;
    versionMeta: string;
    matrixTitle: string;
    matrixMeta: string;
    colCohort: string;
    colKlineCov: string;
    colFundingCov: string;
    colMarkTier: string;
    colL3Rules: string;
    colGaps: string;
    drilldownPrefix: string;
    drilldownEmpty: string;
    readinessTitle: string;
    readinessBadge: string;
    gapsPanelTitle: string;
    gapsPanelMeta: string;
  };
  evidence: {
    title: string;
    meta: string;
    readOnlyBadge: string;
    tabLineage: string;
    tabHypotheses: string;
    tabReplay: string;
    tabCredibility: string;
    parentLineage: string;
    universeVersion: string;
    window: string;
    specSha: string;
    evidenceRef: string;
    inspectPrefix: string;
    inspectSuffix: string;
    hypGuard: string;
    zeroRuns: string;
    replayDesc: string;
    replayEmpty: string;
    pause: string;
    replay: string;
    loopTitle: string;
    loopOn: string;
    loopOff: string;
    cursorEquity: string;
    underwaterDd: string;
    periodReturn: string;
    grossExposure: string;
    fundingCost: string;
    notSaved: string;
    credTitle: string;
  };
  risk: {
    title: string;
    lede: string;
    zeroTrialBadge: string;
    s124Badge: string;
    tailCoLossLabel: string;
    tailCoLossNote: string;
    f3S1CorrLabel: string;
    f3S1CorrNote: string;
    softDeriskLabel: string;
    softDeriskNote: string;
    evtCalibLabel: string;
    evtCalibNote: string;
    fsmTitle: string;
    regimeTitle: string;
    regimeMeta: string;
    corrTitle: string;
    corrMeta: string;
    colPeer: string;
    colWeeklyR: string;
    colMonthlyR: string;
    colDownsideR: string;
    colTail10: string;
    colClusterNote: string;
    evtTitle: string;
    pendingTitle: string;
    pendingMeta: string;
  };
  home: {
    title: string;
    lede: string;
    backendLive: string;
    backendOffline: string;
    authUnknown: string;
    frozenBannerPrefix: string;
    frozenBannerCum: string;
    frozenBannerBook: string;
    frozenBannerTail: string;
    runtimeSafety: string;
    runtimeSafetyNote: string;
    trialsLabel: string;
    contractPrefix: string;
    executablePrefix: string;
    awaitingAuth: string;
    pitReadiness: string;
    pitPathNote: string;
    holdoutLabel: string;
    holdoutNote: string;
    obsTitle: string;
    obsMeta: string;
    obsMarketBadge: string;
    obsMarketTitle: string;
    obsMarketDesc: string;
    obsMarketCta: string;
    obsPitBadge: string;
    obsPitTitle: string;
    obsPitDesc: string;
    obsPitCta: string;
    obsEvidenceBadge: string;
    obsEvidenceTitle: string;
    obsEvidenceDesc: string;
    obsEvidenceCta: string;
    obsRiskBadge: string;
    obsRiskTitle: string;
    obsRiskDesc: string;
    obsRiskCta: string;
    recentTitle: string;
    recentMeta: string;
    colStrategy: string;
    colName: string;
    colMode: string;
    colState: string;
    colOrigin: string;
  };
  liveObs: {
    exitObservatory: string;
    enterObservatory: string;
    carouselTitle: string;
    cyclingPrefix: string;
    carouselOff: string;
    pinnedPrefix: string;
    liveBgPrefix: string;
    framesSuffix: string;
    forecastGuard: string;
    probeTitle: string;
    probingLabel: string;
    probeLabel: string;
    resultsFrozenPrefix: string;
    resultsFrozenCum: string;
    resultsFrozenTail: string;
    legacyFactorTag: string;
    accountingFactorTag: string;
    credPanelTitle: string;
    credPanelMeta: string;
  };
  visuals: {
    asOfBtn: string;
    retroBtn: string;
    asOfBanner: string;
    retroBanner: string;
    fullSnapNotVerified: string;
    hostModePitSqlite: string;
    hostModeMonthlyJson: string;
    hostModeArchiveMeta: string;
    wiringGapShort: string;
    wiringReadyShort: string;
    starTier1: string;
    starTier2: string;
    starTier3: string;
    starCausalHidden: string;
    growthPlay: string;
    growthPause: string;
    growthStepLabel: string;
    growthAllBtn: string;
    riskEvoTitle: string;
    riskEvoMeta: string;
    riskEvoEmpty: string;
    riskEvoDisclosure: string;
    riskEvoExposure: string;
    riskEvoBandFull: string;
    riskEvoBandDerisk: string;
    homeLaunchAmbient: string;
    headerAmbientBtn: string;
  };
  ambient: {
    title: string;
    subtitle: string;
    exit: string;
    autoCycleOff: string;
    autoCycleOn: string;
    pausedByUser: string;
    hiddenPaused: string;
    reducedMotionTag: string;
    configureBtn: string;
    configureTitle: string;
    intervalLabel: string;
    shortcutsHint: string;
    sceneLiveMarket: string;
    sceneTopology: string;
    scenePit: string;
    sceneEvidence: string;
    sceneRisk: string;
    moveUp: string;
    moveDown: string;
    statusLive: string;
    statusReplay: string;
    statusPaused: string;
    statusFrozen: string;
    statusUnavailable: string;
    statusStale: string;
    pauseAction: string;
    resumeAction: string;
    prevScene: string;
    nextScene: string;
  };
}

const ZH: ObservatoryCopy = {
  pit: {
    title: 'PIT 历史数据与合约生命周期观测中心',
    lede: '基于严格因果只读 PIT 引擎与不可变历史快照，观测动态资产池演化、历史排名迁移、合约退市/迁移/代码复用生命周期、数据质量覆盖矩阵与五层研究就绪度。',
    readOnlyBadge: '严格只读 · Holdout < 2026-12-01',
    l2NeqL3Badge: 'L2 数据就绪 ≠ L3 回放资格',
    loadError: '无法加载 PIT 观测数据：',
    hostMode: '当前宿主机解析源',
    snapshots: '历史快照期数',
    distinctDelisted: '历史入池 / 退市迁移币',
    meanFixed20Overlap: '与 fixed_20 均值重合',
    sealedSnapshot: '封存纯 Crypto 快照基线',
    sealedSnapshotNote: '43 退市币 · 99.87% 调仓 bar · 99.74% 资金费',
    wbPitChain: '工作台 PIT 接线状态',
    wbPitChainNote: '仅只读诊断 · 严禁擅自开放回测',
    tabEvolution: '1. 动态资产池演化网络',
    tabBump: '2. 历史排名迁移流图',
    tabLifecycle: '3. 合约生命周期图谱',
    tabQuality: '4. 数据质量与覆盖矩阵',
    tabReadiness: '5. PIT 五层研究就绪度',
    evoTitle: 'PIT 动态资产池演化网络（真实历史回放）',
    evoMetaFallback: '内环：与 fixed_20 重合资产 · 外环：仅动态 PIT 纳入资产 · 连线仅来自真实同池共现或权威迁移关系',
    noSnapshots: '当前宿主机未挂载可用 PIT 历史成员快照。',
    pause: '暂停',
    playHistory: '播放历史',
    overlapFixed20: 'fixed_20 重合',
    entered: '入池',
    exited: '出池',
    innerRing: '内环：与 fixed_20 重合标的',
    outerRing: '外环：PIT 动态独有标的（揭示幸存者偏差）',
    snapshotAt: '时点截面',
    delistedInPool: '含退市/迁移',
    enteredThisPeriod: '本期新入池',
    exitedThisPeriod: '本期出池',
    selectedAssetTrack: '选中资产历史资格追踪',
    bumpTitle: '历史排名迁移流图（严格因果 Bump Chart）',
    bumpMeta: '严格仅读取各历史决策时点已公开可用的真实排名，绝不将后来的退市、改名或排名泄漏到早期时点。',
    bumpBadge: '因果排名演化',
    bumpEmpty: '缺少足够的历史快照期数绘制排名迁移图。',
    reuseTitle: '同名代码复用切分（历史加密退市 → 2026 TradFi）',
    reuseMeta: '按时间切分点严格分离，避免 2026 TradFi 股票永续标签污染历史加密合约。',
    gapsTitle: '真实退市 vs 短归档缺口 vs 历史数据缺失（严格区分）',
    gapsMeta: '严禁将短归档缺口或官方 404 统一归类为退市。',
    lifeTableTitle: '合约生命周期与五级证据置信度明细',
    sourcePrefix: '读取源',
    allLifecycleStates: '全部生命周期状态',
    colSymbol: '合约代码',
    colAssetClass: '资产类别',
    colLifecycle: '生命周期状态',
    colConfidence: '证据置信等级',
    colFirstLast: '归档首末日期',
    colMigration: '迁移去向',
    markTitle: '三层资金费结算标记价溯源分布',
    versionTitle: 'PIT 快照版本索引（旧版 253 币 vs 最终 267 币纯 Crypto）',
    versionMeta: '不可变 SHA256 校验和与规则指纹对照',
    matrixTitle: '逐资产数据质量与缺口矩阵（点击任意行下钻记录）',
    matrixMeta: '覆盖 fixed_20 及关键退市/迁移/复用对照标的',
    colCohort: '所属集合',
    colKlineCov: 'K 线覆盖',
    colFundingCov: '资金费覆盖',
    colMarkTier: '标记价分层',
    colL3Rules: 'L3 交易规则证据',
    colGaps: '已知缺口',
    drilldownPrefix: '质量异常与覆盖下钻：',
    drilldownEmpty: '该标的在当前已知归档缺口台账中无短缺口/404 异常；全市场 L3 历史逐日交易规则与保证金档位仍未具备。',
    readinessTitle: 'PIT 五层研究就绪度严格分离（实时代码反射核验）',
    readinessBadge: '源码签名实时核验',
    gapsPanelTitle: '正式工作台调用链真实接线缺口与待授权实施方案',
    gapsPanelMeta: '由源码签名核验得出；本轮严格遵守只读边界，绝不擅自开放执行链或改动签字指纹。',
  },
  evidence: {
    title: '研究证据、实验血缘与真实历史回放观测中心',
    meta: '基于真实规格指纹、历史研究账本与已落盘结果的只读观测体系；不重跑策略、不消耗试次、不伪造未保存路径。',
    readOnlyBadge: '只读研究证据',
    tabLineage: '1. 实验血缘网络',
    tabHypotheses: '2. 假设与证据地图',
    tabReplay: '3. 真实历史回放',
    tabCredibility: '4. 统计可信度',
    parentLineage: '上游父实验/假设',
    universeVersion: '资产池与版本',
    window: '样本窗口',
    specSha: '规格指纹',
    evidenceRef: '归档依据',
    inspectPrefix: '进入 ',
    inspectSuffix: ' 策略工作台',
    hypGuard: '正收益、正 Sharpe 或单一置信区间绝不等同于显著 Alpha；已冻结的账面剩余试次绝不展示为可使用额度。',
    zeroRuns: '0 实测',
    replayDesc: '直接读取已落盘历史实验记录回放，零策略重跑；与当前实时市场及实盘账户严格隔离。',
    replayEmpty: '当前工作区未发现已落盘的历史实验序列；系统拒绝逆向编造逐期持仓或收益曲线。',
    pause: '暂停',
    replay: '开始回放',
    loopTitle: '用户主动开启历史循环回放（持续标明 HISTORICAL REPLAY）',
    loopOn: '循环：开',
    loopOff: '循环：关',
    cursorEquity: '当前回放净值',
    underwaterDd: '水下回撤',
    periodReturn: '当期收益',
    grossExposure: '总敞口',
    fundingCost: '资金费 / 成本',
    notSaved: '协议未保存',
    credTitle: '多年期跨体制实证可信度审计（MC-20261225-11 · 291 周 · fixed_20）',
  },
  risk: {
    title: '组合风险与市场体制动态观测视图',
    lede: '基于既有研究证据与归档风控输出的零试次只读组合风险分析：涵盖历史风控状态机演化、外生牛熊震荡归因、多策略相关网络与尾部共现、以及已归档 EVT 校准结果。',
    zeroTrialBadge: '零试次只读观测',
    s124Badge: 'S1/S2/S4 生产隔离',
    tailCoLossLabel: 'F3 × S2 最差 10% 尾部共现',
    tailCoLossNote: '达独立期望 (1.00%) 的 2 倍',
    f3S1CorrLabel: 'F3 × S1 月度零相位相关',
    f3S1CorrNote: '熊市强互补（S1 正向对冲）',
    softDeriskLabel: 'MC-11 半仓降风险占比',
    softDeriskNote: '139 / 291 周 · 路径依赖（非恒定低杠杆证明）',
    evtCalibLabel: '1h EVT 尾部校准',
    evtCalibNote: '仅 1h/4h/12h 正向 · >=24h 禁用',
    fsmTitle: '历史风控状态机与总敞口演化（MC-11 291 周）',
    regimeTitle: '外生市场体制条件归因（牛 / 震荡 / 熊）',
    regimeMeta: '严格外生 BTC 趋势体制划分，揭示牛市盈利与熊市承压结构',
    corrTitle: '多策略收益相关性网络与下行尾部亏损共现矩阵',
    corrMeta: '零试次只读对齐 MC-11 与 S1/S2/S3/S4 历史归档序列；清晰识别 F3 × S2 动量反转共尾风险簇。',
    colPeer: '对照策略',
    colWeeklyR: '周度 r',
    colMonthlyR: '月度 r',
    colDownsideR: '下行相关',
    colTail10: '最差10%共现',
    colClusterNote: '风险簇与熊市互补性',
    evtTitle: 'EVT 已归档 1h 风险校准结果（EV-20261221-01）',
    pendingTitle: '待验证风控假设区（严禁当作已获证明结论）',
    pendingMeta: '0.5× 恒定低杠杆、外生熊市减仓及新版风控协议仅呈现为待验证假设。',
  },
  home: {
    title: 'SigForge 全局运行与量化研究态势总览',
    lede: '集实时市场观测、严格因果 PIT 数据底座、实验血缘与统计证据、组合风险体制及严格治理边界于一体的量化研究终端。',
    backendLive: '后端在线',
    backendOffline: '后端离线',
    authUnknown: '授权状态 --',
    frozenBannerPrefix: '研究额度处于硬冻结门禁（',
    frozenBannerCum: '）：全计划累计已用 ',
    frozenBannerBook: '，账面剩余 ',
    frozenBannerTail: '，实际可执行 0。历史研究结果可读、草案编辑开放，禁止发起新试次。',
    runtimeSafety: '运行环境与安全态',
    runtimeSafetyNote: '研究永远不直接授权实盘下单',
    trialsLabel: '研究试次（累计 / 计划）',
    contractPrefix: '合同',
    executablePrefix: '实际可执行',
    awaitingAuth: '待读取权威后端状态',
    pitReadiness: 'PIT 数据资产就绪',
    pitPathNote: '受控只读路径解析',
    holdoutLabel: '确认性 Holdout 防火墙',
    holdoutNote: '探索研究严格隔离于 2026-12-01 UTC 之前',
    obsTitle: '四大专业观测中心（直达入口）',
    obsMeta: '有机融入既有六大工作区，不机械增加一级导航；高频图表与大型历史序列均按需加载。',
    obsMarketBadge: '实时市场',
    obsMarketTitle: '实时市场观测中心',
    obsMarketDesc: '实时 L2 订单簿热力图、动态资产关系网络、HAR-RV 概率预测、衍生品结构与全屏观测专注模式。',
    obsMarketCta: '进入实时市场观测',
    obsPitBadge: 'PIT 历史底座',
    obsPitTitle: 'PIT 数据观测中心',
    obsPitDesc: '动态资产池演化网络、历史排名迁移流图、退市/迁移/代码复用生命周期、质量覆盖矩阵与五层就绪度。',
    obsPitCta: '进入 PIT 数据观测',
    obsEvidenceBadge: '实验血缘',
    obsEvidenceTitle: '研究证据与血缘观测',
    obsEvidenceDesc: '实验血缘关系网络、9 态假设证据地图、已落盘历史回放播放器与多口径 DSR 统计可信度审计。',
    obsEvidenceCta: '进入研究证据中心',
    obsRiskBadge: '组合风控',
    obsRiskTitle: '组合风险与市场体制',
    obsRiskDesc: '零试次只读历史风控状态机、外生牛熊震荡归因、多策略相关性与尾部共现矩阵、及已归档 EVT 校准。',
    obsRiskCta: '进入组合风险观测',
    recentTitle: '近期真实研究事件',
    recentMeta: '当前工作区真实研究账本摘录（只读）',
    colStrategy: '策略',
    colName: '名称',
    colMode: '层级',
    colState: '状态',
    colOrigin: '来源',
  },
  liveObs: {
    exitObservatory: '退出观测模式',
    enterObservatory: '实时观测模式',
    carouselTitle: '用户主动开启六视图轮播（默认关闭，不干扰操作）',
    cyclingPrefix: '轮播中',
    carouselOff: '自动轮播：关',
    pinnedPrefix: '已定格',
    liveBgPrefix: '后台实时',
    framesSuffix: '帧',
    forecastGuard: '严格可比性边界：不同目标（波动率风险 vs 收益分布）、单位、模型版本及预测期限不可混合比较；波动率预测绝不构成价格方向预测。',
    probeTitle: '仅刷新只读市场观测 GET 探针（不触发任何策略研究任务或试次消耗）',
    probingLabel: '只读观测探测中…',
    probeLabel: '刷新只读观测探针',
    resultsFrozenPrefix: '研究额度硬冻结（WORKBENCH_BUDGET_FROZEN）· 累计',
    resultsFrozenCum: '· 可执行 0 · 历史结果保持只读可查',
    resultsFrozenTail: '',
    legacyFactorTag: '非货币历史方向分（非实际盈亏 USDT）',
    accountingFactorTag: '比例毛损益分摊 (USDT · 会计分摊，不可解释为独立因果 Alpha)',
    credPanelTitle: '统计可信度、HAC 有效样本量与外生体制归因',
    credPanelMeta: '严格读取后端持久化统计诊断字段；正收益或单一置信区间不等同于显著 Alpha，跨合同结果禁止直接排名。',
  },
  visuals: {
    asOfBtn: 'AS_OF · 严格因果',
    retroBtn: 'RETROSPECTIVE · 事后复盘',
    asOfBanner: '严格因果 AS_OF 模式：仅展示当前历史时点已公开可用的成员与排名，绝不泄漏未来退市、未来迁移、代码复用或 2026 fixed_20 存活标签。',
    retroBanner: '事后复盘 RETROSPECTIVE 模式：显式叠加后续退市、迁移、代码复用切分与 fixed_20 幸存者对照，严禁当作历史当时点已知信息。',
    fullSnapNotVerified: '完整云端 267 币快照未挂载（FULL_SNAPSHOT_NOT_VERIFIED）',
    hostModePitSqlite: 'PIT SQLite',
    hostModeMonthlyJson: '月度降级快照',
    hostModeArchiveMeta: '仅归档元数据',
    wiringGapShort: '接线待批',
    wiringReadyShort: '已接线',
    starTier1: '核心头部 #1–#4',
    starTier2: '主力中坚 #5–#12',
    starTier3: '外环轮动 #13–#20',
    starCausalHidden: 'AS_OF 模式已隐藏未来标签',
    growthPlay: '逐步展开历程',
    growthPause: '暂停展开',
    growthStepLabel: '实验演进阶段',
    growthAllBtn: '显示全部',
    riskEvoTitle: '历史净值、水下回撤与风险敞口联动演化',
    riskEvoMeta: '直读已落盘只读研究序列（不重跑策略、不消耗试次）；缺逐周状态机明细时诚实标注。',
    riskEvoEmpty: '当前工作区未挂载含敞口轨迹的持久化回放序列，仅展示归档汇总状态机。',
    riskEvoDisclosure: '诚实协议披露：周度孵化归档仅保存净值、回撤与观察敞口，未保存盘中逐小时风控状态机触发日志，绝不逆向伪造。',
    riskEvoExposure: '观察总敞口',
    riskEvoBandFull: '满仓区间 (>0.6×)',
    riskEvoBandDerisk: '降杠杆/半仓 (≤0.6×)',
    homeLaunchAmbient: '进入沉浸观测模式',
    headerAmbientBtn: '观测屏',
  },
  ambient: {
    title: 'SigForge 统一沉浸观测模式',
    subtitle: 'Ambient Observatory · 复用既有四大只读观测体系 · 默认关闭自动轮播 · 严禁实盘下单',
    exit: '退出观测模式 (Esc)',
    autoCycleOff: '自动轮播：关',
    autoCycleOn: '自动轮播：开',
    pausedByUser: '已因交互暂停',
    hiddenPaused: '页面隐藏已暂停',
    reducedMotionTag: '低动效模式',
    configureBtn: '主题与顺序',
    configureTitle: '自定义观测场景开关与轮播顺序',
    intervalLabel: '切换间隔',
    shortcutsHint: '快捷键：Esc 退出 · Space 暂停/继续 · ←/→ 切换场景 · A 自动轮播',
    sceneLiveMarket: '实时市场与盘口',
    sceneTopology: '系统数据流拓扑',
    scenePit: 'PIT 资产池星图',
    sceneEvidence: '研究证据与回放',
    sceneRisk: '组合风控与体制',
    moveUp: '上移',
    moveDown: '下移',
    statusLive: 'LIVE',
    statusReplay: 'HISTORICAL REPLAY',
    statusPaused: 'PAUSED',
    statusFrozen: 'FROZEN 15/30',
    statusUnavailable: 'UNAVAILABLE',
    statusStale: 'STALE',
    pauseAction: '暂停',
    resumeAction: '继续',
    prevScene: '上一场景',
    nextScene: '下一场景',
  },
};

const EN: ObservatoryCopy = {
  pit: {
    title: 'PIT Data Observatory',
    lede: 'Strictly causal, read-only Point-in-Time Binance USD-M universe evolution, ranking migration flow, contract lifecycle taxonomy, quality coverage matrix, and 5-layer research readiness.',
    readOnlyBadge: 'READ-ONLY · HOLDOUT < 2026-12-01',
    l2NeqL3Badge: 'L2 READY != L3 ELIGIBLE',
    loadError: 'Failed to load PIT observatory: ',
    hostMode: 'Host Data Source Mode',
    snapshots: 'Historical Snapshots',
    distinctDelisted: 'Distinct / Delisted Assets',
    meanFixed20Overlap: 'Mean Fixed-20 Overlap',
    sealedSnapshot: 'Sealed Pure-Crypto Snapshot',
    sealedSnapshotNote: '43 delisted · 99.87% t_dec · 99.74% funding',
    wbPitChain: 'Workbench PIT Chain',
    wbPitChainNote: 'Read-only audit · never auto-enabled',
    tabEvolution: '1. Dynamic Pool Network',
    tabBump: '2. Ranking Migration Flow',
    tabLifecycle: '3. Contract Lifecycle Map',
    tabQuality: '4. Quality & Evidence Matrix',
    tabReadiness: '5. PIT Research Readiness',
    evoTitle: 'PIT Dynamic Universe Evolution Network (Historical Replay)',
    evoMetaFallback: 'Inner ring: Fixed-20 overlap · Outer ring: PIT-only dynamic members · Edges: authentic co-membership / migrations only',
    noSnapshots: 'No PIT historical snapshots mounted on this host.',
    pause: 'Pause',
    playHistory: 'Play History',
    overlapFixed20: 'Overlap Fixed-20',
    entered: 'Entered',
    exited: 'Exited',
    innerRing: 'INNER RING: FIXED-20 OVERLAP',
    outerRing: 'OUTER RING: PIT-ONLY DYNAMIC ASSETS (SURVIVORSHIP-FREE)',
    snapshotAt: 'Snapshot',
    delistedInPool: 'Delisted in pool',
    enteredThisPeriod: 'Entered This Period',
    exitedThisPeriod: 'Exited This Period',
    selectedAssetTrack: 'Selected Asset Track',
    bumpTitle: 'Historical Ranking Migration Flow (Causal Bump Chart)',
    bumpMeta: 'Strictly reads causal PIT ranks available at each decision date — zero future identity or delisting leak.',
    bumpBadge: 'CAUSAL RANKING FLOW',
    bumpEmpty: 'Insufficient PIT periods for bump chart.',
    reuseTitle: 'Ticker Reuse Splits (Crypto -> 2026 TradFi)',
    reuseMeta: 'Causal split timestamps prevent 2026 TradFi labels from erasing historical crypto contracts.',
    gapsTitle: 'Delistings vs Short Archive Gaps vs Missing Data',
    gapsMeta: 'Short Binance Vision archive gaps (e.g. 2022-04-01 48h) are NEVER misclassified as delistings.',
    lifeTableTitle: 'Contract Lifecycle & Evidence Confidence Registry',
    sourcePrefix: 'Source',
    allLifecycleStates: 'All Lifecycle States',
    colSymbol: 'Symbol',
    colAssetClass: 'Asset Class',
    colLifecycle: 'Lifecycle',
    colConfidence: 'Evidence Confidence',
    colFirstLast: 'First / Last Observed',
    colMigration: 'Migration Target',
    markTitle: '3-Tier Settlement Mark Price Breakdown',
    versionTitle: 'PIT Snapshot Version Index (253 vs 267 Pure Crypto)',
    versionMeta: 'Immutable SHA256 hashes & rule fingerprints',
    matrixTitle: 'Per-Asset Coverage Matrix (Click Row to Drill Down)',
    matrixMeta: 'Fixed-20 + key delisted/reused benchmark symbols',
    colCohort: 'Cohort',
    colKlineCov: 'Kline Coverage',
    colFundingCov: 'Funding Coverage',
    colMarkTier: 'Mark Price Tier',
    colL3Rules: 'L3 Rules Evidence',
    colGaps: 'Gaps',
    drilldownPrefix: 'Quality Drilldown:',
    drilldownEmpty: 'No documented archive gap/delisting anomalies for this symbol in local metadata; L3 historical exchange rules remain missing across all symbols.',
    readinessTitle: 'PIT 5-Layer Research Readiness Separation',
    readinessBadge: 'LIVE CODE INTROSPECTION',
    gapsPanelTitle: 'Verified Workbench Call-Chain Wiring Gaps (Pending Owner Authorization)',
    gapsPanelMeta: 'Honest evidence from live inspect.signature — never auto-wired without owner approval.',
  },
  evidence: {
    title: 'Research Evidence & Experiment Lineage Observatory',
    meta: 'Authentic experiment lineage DAG, 9-state hypothesis map, read-only historical replay, and multi-definition DSR credibility.',
    readOnlyBadge: 'READ-ONLY EVIDENCE',
    tabLineage: '1. Experiment Lineage',
    tabHypotheses: '2. Hypothesis Map',
    tabReplay: '3. Historical Replay',
    tabCredibility: '4. DSR & Credibility',
    parentLineage: 'Parent Lineage',
    universeVersion: 'Universe / Version',
    window: 'Window',
    specSha: 'Spec SHA256',
    evidenceRef: 'Evidence Ref',
    inspectPrefix: 'Inspect ',
    inspectSuffix: ' Workbench',
    hypGuard: 'Positive return, positive Sharpe, or a single marginal confidence interval NEVER equals statistically significant Alpha. Frozen remaining trials are NOT usable quota.',
    zeroRuns: '0 runs',
    replayDesc: 'Direct read-only playback of persisted historical artifacts — zero re-execution, strictly distinct from live market & account.',
    replayEmpty: 'No persisted historical equity sequences found in current workspace.',
    pause: 'Pause',
    replay: 'Replay',
    loopTitle: 'Opt-in historical replay loop (always badged HISTORICAL REPLAY)',
    loopOn: 'Loop: On',
    loopOff: 'Loop: Off',
    cursorEquity: 'Cursor Equity',
    underwaterDd: 'Underwater Drawdown',
    periodReturn: 'Period Return',
    grossExposure: 'Gross Exposure',
    fundingCost: 'Funding / Cost',
    notSaved: 'Not saved',
    credTitle: 'Multi-Year Cross-Regime Benchmark Credibility (MC-20261225-11 · 291w · fixed_20)',
  },
  risk: {
    title: 'Portfolio Risk & Market Regime Observatory',
    lede: 'Zero-trial read-only analysis of historical risk FSM transitions, exogenous BTC regime attribution, multi-strategy correlation & tail co-occurrence, and archived 1h EVT calibration.',
    zeroTrialBadge: 'ZERO-TRIAL READ-ONLY',
    s124Badge: 'S1/S2/S4 UNMODIFIED',
    tailCoLossLabel: 'Momentum Cluster Tail Co-Loss',
    tailCoLossNote: '2x independent 1.00% baseline',
    f3S1CorrLabel: 'F3 x S1 Monthly Correlation',
    f3S1CorrNote: 'Strong bear-market complementarity',
    softDeriskLabel: 'MC-11 SOFT_DERISK Share',
    softDeriskNote: '139 / 291 weeks · path-dependent',
    evtCalibLabel: '1h EVT Calibration',
    evtCalibNote: 'Valid 1h/4h/12h · >=24h disabled',
    fsmTitle: 'Historical Risk FSM & Gross Exposure Evolution',
    regimeTitle: 'Exogenous BTC Market Regime Conditional Attribution',
    regimeMeta: 'Strictly exogenous BTC trend classification (no target leakage)',
    corrTitle: 'Multi-Strategy Return Correlation Network & Downside Tail Co-Occurrence',
    corrMeta: 'Read-only alignment of MC-11/12 against historical incubation records (S1/S2/S3/S4) strictly < 2026-12-01 UTC.',
    colPeer: 'Peer Strategy',
    colWeeklyR: 'Weekly r',
    colMonthlyR: 'Monthly r',
    colDownsideR: 'Downside r',
    colTail10: 'Worst 10% Tail',
    colClusterNote: 'Risk Cluster & Bear Note',
    evtTitle: 'Archived 1h EVT Risk Calibration (EV-20261221-01)',
    pendingTitle: 'Pending Unverified Risk Hypotheses (Strictly Isolated)',
    pendingMeta: '0.5x constant leverage & bear scaling remain unverified until controlled PIT trials are authorized.',
  },
  home: {
    title: 'SigForge Quantitative Research & Live Observatory',
    lede: 'Professional Quantitative Research Terminal x Live Market Observatory x PIT Data Observatory x Research Evidence & Risk Observatory.',
    backendLive: 'BACKEND LIVE',
    backendOffline: 'BACKEND OFFLINE',
    authUnknown: 'AUTH --',
    frozenBannerPrefix: 'Research budget hard-frozen (',
    frozenBannerCum: '): cumulative ',
    frozenBannerBook: ', book remaining ',
    frozenBannerTail: ', executable 0. Historical evidence and draft editing stay open.',
    runtimeSafety: 'Runtime / Safety',
    runtimeSafetyNote: 'Research never authorizes live orders',
    trialsLabel: 'Research Trials (Cum / Cap)',
    contractPrefix: 'Contract',
    executablePrefix: 'Executable',
    awaitingAuth: 'Awaiting backend authority',
    pitReadiness: 'PIT Data Readiness',
    pitPathNote: 'Controlled path resolution',
    holdoutLabel: 'Holdout Firewall',
    holdoutNote: 'Strictly < 2026-12-01 UTC for exploration',
    obsTitle: 'Observatory Terminals (Direct Entry)',
    obsMeta: 'Integrated inside existing workbenches without bloating top-level navigation; every module loads on demand.',
    obsMarketBadge: 'Live Market',
    obsMarketTitle: 'Live Market Observatory',
    obsMarketDesc: 'L2 liquidity heatmap, asset correlation network, HAR-RV probabilistic forecast, derivatives & observatory focus mode.',
    obsMarketCta: 'Open Market Observatory',
    obsPitBadge: 'PIT Universe',
    obsPitTitle: 'PIT Data Observatory',
    obsPitDesc: 'Causal dynamic pool evolution, ranking migration bump chart, contract lifecycle taxonomy, quality matrix & 5-layer readiness.',
    obsPitCta: 'Open PIT Observatory',
    obsEvidenceBadge: 'Evidence & Replay',
    obsEvidenceTitle: 'Research Evidence Observatory',
    obsEvidenceDesc: 'Experiment lineage DAG, 9-state hypothesis map, read-only historical replay player & multi-definition DSR credibility.',
    obsEvidenceCta: 'Open Evidence Observatory',
    obsRiskBadge: 'Risk & Regimes',
    obsRiskTitle: 'Portfolio Risk & Regimes',
    obsRiskDesc: 'Zero-trial read-only risk FSM timeline, exogenous regime attribution, F3xS1/S2/S4 tail co-loss & archived 1h EVT calibration.',
    obsRiskCta: 'Open Risk Observatory',
    recentTitle: 'Recent Real Research Events',
    recentMeta: 'Read-only ledger excerpt from active workspace',
    colStrategy: 'Strategy',
    colName: 'Name',
    colMode: 'Mode',
    colState: 'State',
    colOrigin: 'Origin',
  },
  liveObs: {
    exitObservatory: 'Exit Observatory',
    enterObservatory: 'Observatory Mode',
    carouselTitle: 'Opt-in view rotation (OFF by default)',
    cyclingPrefix: 'Cycling',
    carouselOff: 'Auto-Cycle: Off',
    pinnedPrefix: 'Pinned',
    liveBgPrefix: 'Live bg',
    framesSuffix: 'frames',
    forecastGuard: 'Strict Comparison Guard: Do not mix comparisons across distinct targets (volatility vs return), units, model versions, or horizons; volatility forecasts never imply price direction.',
    probeTitle: 'Triggers read-only market observation GET endpoints only (zero research trials)',
    probingLabel: 'Probing Read-Only GET...',
    probeLabel: 'Refresh Observation Probe',
    resultsFrozenPrefix: 'Budget Hard-Frozen (WORKBENCH_BUDGET_FROZEN) · Cumulative',
    resultsFrozenCum: '· Executable 0 · Historical results remain read-only',
    resultsFrozenTail: '',
    legacyFactorTag: 'Non-Monetary Legacy Alignment Score (Not USD PnL)',
    accountingFactorTag: 'Proportional Gross PnL Share (USD · Accounting Allocation, Not Causal Alpha)',
    credPanelTitle: 'Statistical Credibility, HAC Diagnostics & Regime Attribution',
    credPanelMeta: 'Read-only metrics_v2 & diagnostics readout; positive Sharpe alone never qualifies as statistically significant Alpha.',
  },
  visuals: {
    asOfBtn: 'AS_OF · Causal',
    retroBtn: 'RETROSPECTIVE · Post-Hoc',
    asOfBanner: 'Strict Causal AS_OF Mode: Displays only membership & rankings available at the historical timestamp. Zero leakage of future delistings, migrations, ticker reuses, or 2026 fixed_20 survivorship.',
    retroBanner: 'RETROSPECTIVE Review Mode: Explicitly overlays subsequent delistings, migrations, ticker-reuse splits, and fixed_20 comparison — never treat as known at historical decision time.',
    fullSnapNotVerified: 'Full 267-Symbol Cloud Snapshot Not Mounted (FULL_SNAPSHOT_NOT_VERIFIED)',
    hostModePitSqlite: 'PIT SQLite',
    hostModeMonthlyJson: 'Monthly Fallback',
    hostModeArchiveMeta: 'Archive Metadata',
    wiringGapShort: 'Wiring Blocked',
    wiringReadyShort: 'Wired',
    starTier1: 'Core Tier #1–#4',
    starTier2: 'Mid Orbital #5–#12',
    starTier3: 'Outer Rotation #13–#20',
    starCausalHidden: 'Hidden in AS_OF mode',
    growthPlay: 'Play Growth',
    growthPause: 'Pause Growth',
    growthStepLabel: 'Lineage Stage',
    growthAllBtn: 'Show All',
    riskEvoTitle: 'Synchronized Equity, Underwater Drawdown & Exposure Evolution',
    riskEvoMeta: 'Direct read-only persisted research series (zero re-execution, zero trials); missing intra-week FSM logs honestly disclosed.',
    riskEvoEmpty: 'No persisted replay series with exposure trajectory in active workspace; archived FSM summary shown above.',
    riskEvoDisclosure: 'Honest Protocol Disclosure: Weekly archive stores equity, drawdown, and observed exposure only — intra-week FSM trigger logs are not saved and never reverse-engineered.',
    riskEvoExposure: 'Observed Exposure',
    riskEvoBandFull: 'Full Risk (>0.6x)',
    riskEvoBandDerisk: 'Reduced / De-Risk (<=0.6x)',
    homeLaunchAmbient: 'Ambient Observatory',
    headerAmbientBtn: 'Ambient',
  },
  ambient: {
    title: 'SigForge Ambient Observatory Mode',
    subtitle: 'Unified Display Mode · Reuses Existing 4 Read-Only Observatories · Auto-Cycle OFF by Default',
    exit: 'Exit Ambient (Esc)',
    autoCycleOff: 'Auto-Cycle: Off',
    autoCycleOn: 'Auto-Cycle: On',
    pausedByUser: 'Paused on Interaction',
    hiddenPaused: 'Paused (Tab Hidden)',
    reducedMotionTag: 'Reduced Motion',
    configureBtn: 'Scenes & Order',
    configureTitle: 'Configure Active Observatory Scenes & Rotation Order',
    intervalLabel: 'Interval',
    shortcutsHint: 'Shortcuts: Esc Exit · Space Pause · ←/→ Switch Scene · A Auto-Cycle',
    sceneLiveMarket: 'Live Market & Book',
    sceneTopology: 'System Data Flow',
    scenePit: 'PIT Asset Star Map',
    sceneEvidence: 'Evidence & Replay',
    sceneRisk: 'Portfolio Risk',
    moveUp: 'Up',
    moveDown: 'Down',
    statusLive: 'LIVE',
    statusReplay: 'HISTORICAL REPLAY',
    statusPaused: 'PAUSED',
    statusFrozen: 'FROZEN 15/30',
    statusUnavailable: 'UNAVAILABLE',
    statusStale: 'STALE',
    pauseAction: 'Pause',
    resumeAction: 'Resume',
    prevScene: 'Prev Scene',
    nextScene: 'Next Scene',
  },
};

export function getObservatoryCopy(locale: Locale): ObservatoryCopy {
  return locale === 'en' ? EN : ZH;
}
