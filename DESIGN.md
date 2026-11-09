---
name: SigForge Alpha OS
description: 一个可以整天坐在它面前的交易终端：静止、清澈的空气，覆盖在精确的仪器之上。
colors:
  canvas: "#eef2f7"
  surface: "#ffffff"
  inset: "#f2f5f9"
  line: "#e3e9f0"
  line-strong: "#d2dae4"
  ink: "#13243f"
  ink-2: "#33445b"
  ink-3: "#536176"
  ink-4: "#5f6c7f"
  ink-on-solid: "#f2f5f9"
  mute-solid: "#9aa6b5"
  tide: "#1b58aa"
  tide-soft: "#edf4fd"
  tide-border: "#c7dbf5"
  up: "#0d7a50"
  up-soft: "#ebf8f1"
  down: "#c22c44"
  down-soft: "#fdeff1"
  danger-solid: "#bd2b43"
  warn: "#9a5c0a"
  warn-soft: "#fdf6e7"
  sim: "#4e41bb"
  sim-soft: "#f2f0fd"
  sim-border: "#d3cef8"
  scrim: "rgb(12 26 49 / 0.38)"
typography:
  overview-title:
    fontFamily: "Inter Variable, Noto Sans SC Variable, PingFang SC, Microsoft YaHei UI, system-ui, sans-serif"
    fontSize: "1.75rem"
    fontWeight: 700
    lineHeight: 1.25
    letterSpacing: "-0.025em"
  display:
    fontFamily: "Inter Variable, Noto Sans SC Variable, PingFang SC, Microsoft YaHei UI, system-ui, sans-serif"
    fontSize: "1.5rem"
    fontWeight: 700
    lineHeight: 1.333
    letterSpacing: "-0.025em"
    fontFeature: "\"tnum\", \"cv11\", \"ss01\""
  headline:
    fontFamily: "Inter Variable, Noto Sans SC Variable, PingFang SC, Microsoft YaHei UI, system-ui, sans-serif"
    fontSize: "1.125rem"
    fontWeight: 660
    lineHeight: 1.556
  title:
    fontFamily: "Inter Variable, Noto Sans SC Variable, PingFang SC, Microsoft YaHei UI, system-ui, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 660
    lineHeight: 1.43
  nav:
    fontFamily: "Inter Variable, Noto Sans SC Variable, PingFang SC, Microsoft YaHei UI, system-ui, sans-serif"
    fontSize: "13px"
    fontWeight: 500
    lineHeight: 1.5
  body:
    fontFamily: "Inter Variable, Noto Sans SC Variable, PingFang SC, Microsoft YaHei UI, system-ui, sans-serif"
    fontSize: "0.75rem"
    fontWeight: 400
    lineHeight: 1.333
    fontFeature: "\"tnum\", \"cv11\", \"ss01\""
  label:
    fontFamily: "Inter Variable, Noto Sans SC Variable, PingFang SC, Microsoft YaHei UI, system-ui, sans-serif"
    fontSize: "11px"
    fontWeight: 600
    lineHeight: 1.5
    fontFeature: "\"tnum\", \"cv11\", \"ss01\""
  code:
    fontFamily: "JetBrains Mono Variable, ui-monospace, Cascadia Mono, Consolas, monospace"
    fontSize: "11px"
    fontWeight: 400
    lineHeight: 1.5
rounded:
  sm: "6px"
  md: "8px"
  lg: "10px"
  xl: "14px"
  2xl: "20px"
  full: "9999px"
spacing:
  hairline-gap: "4px"
  tight: "8px"
  inner: "12px"
  gutter-sm: "16px"
  card: "20px"
  section: "24px"
  page-bottom: "40px"
components:
  button-primary:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.ink-on-solid}"
    typography: "{typography.label}"
    rounded: "{rounded.full}"
    padding: "6px 16px"
  button-primary-hover:
    backgroundColor: "{colors.ink-2}"
  button-secondary:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.full}"
    padding: "6px 14px"
  button-card-action:
    backgroundColor: "{colors.tide}"
    textColor: "{colors.ink-on-solid}"
    rounded: "{rounded.md}"
    padding: "8px 16px"
  button-card-neutral:
    backgroundColor: "{colors.line}"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
    padding: "8px 16px"
  button-danger:
    backgroundColor: "{colors.danger-solid}"
    textColor: "#ffffff"
    rounded: "{rounded.md}"
    padding: "8px 16px"
  nav-pill:
    textColor: "{colors.ink-3}"
    typography: "{typography.nav}"
    rounded: "{rounded.full}"
    padding: "6px 14px"
  nav-pill-active:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    rounded: "{rounded.full}"
    padding: "6px 14px"
  env-segment-mainnet-active:
    backgroundColor: "{colors.danger-solid}"
    textColor: "#ffffff"
    rounded: "{rounded.full}"
    padding: "4px 12px"
  sim-badge:
    backgroundColor: "{colors.sim-soft}"
    textColor: "{colors.sim}"
    typography: "{typography.label}"
    rounded: "{rounded.full}"
    padding: "2px 8px"
  card:
    backgroundColor: "{colors.surface}"
    rounded: "{rounded.xl}"
    padding: "20px"
  modal:
    backgroundColor: "{colors.surface}"
    rounded: "{rounded.2xl}"
    padding: "24px"
  overview-card:
    backgroundColor: "{colors.surface}"
    rounded: "{rounded.xl}"
    padding: "20px"
  overview-panel:
    backgroundColor: "{colors.inset}"
    rounded: "{rounded.lg}"
    padding: "16px"
  input:
    backgroundColor: "{colors.inset}"
    textColor: "{colors.ink}"
    rounded: "{rounded.xl}"
    padding: "10px 16px 10px 36px"
---

# Design System: SigForge Alpha OS

## Overview

**Creative North Star: "清澈空气中的精密仪器"（Clear Air over Precise Instruments）**

SigForge 的前端是所有者一个人长时间盯着的交易终端：读行情、读账户、读研究证据与风险状态，然后有意识地批准或拒绝。设计论点是"一个可以整天坐在它面前的交易终端"，主动拒绝这个品类的默认样式（近黑玻璃、霓虹青、发光边框）。世界由冷雾色画布、白色工作面、发丝级的藏青灰边线、柔和而拉长的阴影、深藏青墨色和唯一一个潮汐蓝强调色构成。信息密度保持交易终端的水准（大部分文字在 11-12px），靠留白、低对比边线和缓慢的动效让长时间阅读不累，即"有空气的密度"。

平静从不软化真相。这是从 PRODUCT.md 继承的四条原则落到视觉上的样子：**真相先于舒适**（失败、缺失、UNKNOWN 不会被柔和的界面掩盖成通过，缺失值一律显示中性色的 "--"）；**刻意的动作**（触及资金、授权、审批的控件都显式标注、需要确认、主网永远读作危险）；**有空气的密度**；**研究与生产在视觉上分开**（模拟、沙盒、模型建议一律用鸢尾紫标出，永远不与执行真相混色）。系统的签名是"风险天气地平线"：页头的天空色带随后端安全状态变色，状态点以 4 秒周期呼吸而不是闪烁。只有浅色主题（所有者 2026-11-07 决定），没有深色模式。

**calm.com 参考如何被翻译。** 所有者指定 calm.com 为参考（研究截图 `.impeccable/research/calm-a.png`、`calm-b.png`、`calm-c.png`：通栏的蓝天渐变、白色药丸形主按钮、大面积留白）。被拿来作为"语言"的是：空气感（大留白、低对比的层次）、柔和的天空渐变（转译成随风险状态变色的页头地平线，而不是装饰性的天空）、药丸形控件（页头导航、环境分段控件、状态胶囊、主操作）、柔和拉长的阴影、呼吸式动效。刻意没有拿的是：它的摄影与插画、云和天空的图像、品牌饱和蓝调色板、营销页的页面结构与满屏 hero。SigForge 的天空只是一条高约 104px 的色带，下面全部是工作面。

唯一一个"阅读型"页面是**工作流总览**（`#/workflow`，所有者 2026-11-09 批准的提示词）：在页头之下的工作区里，用一个居中标题和四张便当卡片讲清"数据 → 因子研究 → 组合 → 执行与监控"这条主线。它沿用同一套画布、卡片、字体和语义色，不是满屏 hero，没有图片，也不放任何下单、批准或改变风险的控件（见 Components 的 Workflow Overview）。

**Key Characteristics:**
- 冷雾色画布上的白色卡片，发丝级边线加柔和的藏青投影，层次靠色调而不是重阴影。
- 一个强调色：潮汐蓝只用于选中态与主要动作；其余颜色全部是语义色（涨跌、警示、模拟、危险）。
- 页头是风险天气地平线：晴（NORMAL）、薄霾（降级）、灰暖（UNKNOWN）、黄昏粉（HALTED），1.6 秒渐变过渡。
- Inter 加表格数字承担全部界面文字；JetBrains Mono 只出现在代码、命令和原始错误里。
- 两级导航：页头药丸导航，工作台内的下划线子导航，两者从不竞争。
- 动效慢而轻：240ms 缓出过渡，4 秒呼吸状态点，尊重减少动效设置。

**Anti-Slop 准则（SigForge 版）。** 外部"深黑静谧研究实验室"规范里的反 AI 套路准则（所有者 2026-11-09 要求纳入），按本系统的浅色论点改写后执行：
- **药丸限定**：药丸只给全局控件、状态胶囊和 SimBadge，不做装饰性药丸（外部规范的 Zero-Pill 在这里对应 The Pill-Is-Global Rule，见 Shapes）。
- **去伪代码前缀**：等宽字体只写仓库里真实存在的命令、文件和标识符，不加 `$`、`>`、`//`、方括号标识之类的装饰前缀（The Real-Command Rule，见 Typography）。
- **禁止虚构遥测指示灯**：状态点、呼吸动画、"实时/在线/运行中"字样只由真实的后端状态驱动（The Bound-Indicator Rule，见 Components）。
- **纯 CSS 与内联矢量**：图标与插图全部是线性 SVG 和 CSS，不用位图、照片、emoji 或图标字体（The Drawn-Not-Pasted Rule，见 Shapes）。
- **真实的操作反馈**：Toast 只报告真实动作的真实结果（The Real-Result Toast Rule，见 Components）。

外部规范的近黑画布（#0F1112）、石墨渐变卡片、衬线展示字（Newsreader）、全小型大写的等宽按钮与编号不采用：它们正是 Don'ts 里明确拒绝的品类默认样式，对应的浅色写法见各节。

## Colors

冷而清透的雾蓝灰中性色承载一切，只有一个潮汐蓝强调色，所有其他色相都是有固定含义的语义色。

### Primary
- **潮汐蓝（Tide Blue）** (#1b58aa)：选中态、主要动作、焦点环、光标颜色、当前导航图标。卡片内的主操作按钮用它做实底（白字）。浅底版本 **潮汐浅底**（#edf4fd）用于选中的交易对胶囊和选中表格行，**潮汐边线**（#c7dbf5）同时是文本选区底色。

### Secondary
- **涨 / 通过绿（Up Green）** (#0d7a50)：只用于方向（多、涨）、正向盈亏和通过状态；浅底 #ebf8f1。
- **跌 / 危险红（Down Rose）** (#c22c44)：只用于方向（空、跌）、负向盈亏、失败、HALTED、主网和危险操作；危险实底 #bd2b43（白字），浅底 #fdeff1。

### Tertiary
- **警示琥珀（Caution Amber）** (#9a5c0a)：只用于警示、降级、待定、未认证；浅底 #fdf6e7。
- **鸢尾紫（Iris）** (#4e41bb)：保留给一切模拟、沙盒、纸面、fixture 和模型建议内容，浅底 #f2f0fd，边线 #d3cef8。

### Neutral
- **冷雾画布（Mist Canvas）** (#eef2f7)：页面底色、`html` 背景和 `theme-color`。方向合同写的是 #f1f4f8，实际构建调深到 #eef2f7，让白色卡片在大屏上更容易分层；以构建为准。
- **工作面白（Surface）** (#ffffff)：卡片、弹窗、页头下方的交易对条（95% 不透明加轻微模糊）。
- **内嵌浅底（Inset）** (#f2f5f9)：卡片内的次级区块、输入框底色、表头。
- **发丝边线（Line）** (#e3e9f0) 与 **强边线（Line Strong）** (#d2dae4)：卡片边框、分隔线、表格行线；悬停时边线升到强边线。
- **深藏青墨（Ink）** (#13243f)：标题、关键数字、页头深色主按钮的实底。
- **正文墨（Ink 2）** (#33445b)：`body` 默认文字色。
- **次级墨（Ink 3 / Ink 4）** (#536176 / #5f6c7f)：标签、说明、未选中导航、占位符。
- **实底上的近白墨（Ink on Solid）** (#f2f5f9)：所有实底按钮上的文字。
- **静默实底（Mute Solid）** (#9aa6b5)：断开状态点、分隔小圆点、图表十字线。
- **遮罩（Scrim）** (rgb(12 26 49 / 0.38))：弹窗背后的遮罩，配 2px 背景模糊。

### Colour roles

**角色色阶（迁移机制）。** 为了在不重写每个组件的前提下把大量遗留的 Tailwind 色名转成浅色主题，`frontend/src/index.css` 把 slate、cyan、emerald、rose/red、amber、indigo、blue、violet/purple 这些色名**按角色而不是按明度**重新定义：

- 950-900：带色调的浅底（`bg-cyan-950` = 潮汐浅底）
- 800-700：发丝线与边框（`border-slate-800` = 发丝边线）
- 600-500：实底填充，配白字（`bg-cyan-600` = 潮汐实底按钮）
- 400-100：文字墨色（`text-slate-100` = 最深的标题墨 #13243f）
- `text-slate-950` 是实底上的近白墨 #f2f5f9。

色名与角色的映射固定：cyan = 潮汐，emerald = 涨/通过，rose 与 red = 跌/危险，amber = 警示，indigo = 鸢尾（模拟），slate = 中性。**新代码使用语义 token**（`canvas`、`surface`、`inset`、`line`、`line-strong`、`ink`、`ink-2`..`ink-4`、`tide`、`tide-soft`、`up`、`down`、`warn`、`sim`、`scrim`），只有在与周围遗留代码保持一致时才写角色色阶类名。不要按 Tailwind 原本的明度直觉去读这些类名：`slate-100` 是最深色，不是最浅色。

### Charts

所有图表引擎（lightweight-charts、自研 SVG 引擎、TradingView 组件）共享 `frontend/src/theme/chartPalette.ts` 一个来源，保证一根蜡烛在任何引擎里含义相同：白底、#eef2f7 网格、#e3e9f0 坐标轴、#9aa6b5 十字线。蜡烛涨 #0f8a5f、跌 #d03a52，比界面 token 的涨跌色略亮，以便在细蜡烛和量柱（28%/26% 透明度）上可辨；这是图表专用的值，不要回流到界面文字。

指标线是分类色，不是语义色，只出现在绘图区和它的图例里：主序列用潮汐蓝 #1b58aa（MA50、DIF、RSI），第二序列用赭色 #c27c12（MA20、DEA，沿用交易终端里均线的常规读法）。赭色比警示琥珀 #9a5c0a 更亮更暖，在绘图区之外不使用，也不承担"警示"含义；图例与读数文字用琥珀墨（amber-400），因为赭色本身在白底上不足以承载 11px 文字。鸢尾紫不进入任何图表。RSI 超买/超卖参考线沿用涨跌色（超买红、超卖绿），中线 #d2dae4。

### Named Rules

**The One Tide Rule.** 潮汐蓝是唯一的强调色，只表示"当前选中"或"主要动作"。它不是装饰，不用来给标题上色，也不用来表示好坏。

**The Iris Quarantine Rule.** 鸢尾紫只表示模拟、沙盒、纸面、fixture 或模型建议，永远不出现在执行真相上（真实持仓、成交、账户余额）。任何模拟结果都要带 SimBadge。

**The Direction-Only Rule.** 绿与红只表示方向和盈亏（以及通过/失败）。涨 = 绿，跌 = 红，这是所有者的阅读习惯，不可反转。琥珀只表示警示（图表绘图区里的赭色第二序列是分类色，见 Charts）。

**The Neutral Absence Rule.** 缺失值显示 "--"，颜色用中性墨，永远不是红或绿；UNKNOWN、INSUFFICIENT、NOT_RUN 永远不渲染成通过色。

## Typography

**Display Font:** Inter Variable（回退 Inter、Noto Sans SC Variable、PingFang SC、Microsoft YaHei UI、system-ui）
**Body Font:** 同上，单一 UI 字族
**Label/Mono Font:** JetBrains Mono Variable（回退 ui-monospace、Cascadia Mono、Consolas），只通过 `font-code` 工具类和 `pre`/`code`/`kbd` 使用

**Character:** 一个干活的无衬线字族承担全部界面，表格数字（`tabular-nums`）全局开启，加 `cv11`、`ss01` 让数字和字形更清晰；中文由 Noto Sans SC 承接。字重整体压低：`font-bold` 渲染为 620、`font-extrabold` 为 660、`font-black` 为 700，平静而不喊叫。三套字体全部经 `@fontsource-variable` 自托管，不依赖外部 CDN。

### Hierarchy
- **Overview Title**（700，28px，1.25，-0.025em）：只用于工作流总览的居中标题；品牌词用深墨 700，其余用次级墨，强调靠字重和墨色深浅，不用斜体、衬线或渐变字。
- **Display**（700，24px，1.333，-0.025em）：当前价格这类单个主读数，只在图表卡片顶部出现。
- **Headline**（660，18px，1.556）：弹窗标题（主网确认、熔断、紧急平仓、交易对目录），以及工作流总览的四张大卡标题。
- **Title**（660，14px，1.43）：卡片标题，旁边配一个 16px 线性图标。
- **Nav**（500，13px）：页头药丸导航与工作台子导航；子导航选中时升到 600。
- **Body**（400，12px，1.333）：界面正文、表格、键值对的主体；说明性长文本限制在 72ch。
- **Label**（500-600，11px）：标签、胶囊、徽章、表头、时间戳。11px 是全站最小字号。
- **Code**（400，11px，JetBrains Mono）：CLI 命令、原始错误信息、后端原因字符串，长串用 `overflow-wrap: anywhere` 断行。

### Named Rules

**The No-Costume-Mono Rule.** 遗留的 `font-mono` 类故意映射到 Inter：数据依靠表格数字对齐，而不是靠等宽字体扮演"终端感"。真正的等宽字体只用 `font-code`，只给代码、命令和原始错误。

**The One-Plus-One Rule.** 一个 UI 字族（Inter + Noto Sans SC）承担标题、正文、标签、按钮、编号和全部数字（表格数字）；一个代码字族（JetBrains Mono）只写代码、命令、文件名、路径和编号类标识符（如 `H-LOWVOL-1W`）。这是外部规范"2 + 1 规则"的本系统写法：不加衬线展示字，不用斜体强调（中文没有斜体），不用 `all-small-caps`；全大写只出现在数据本身就是大写的枚举值上（PASS、NOT_RUN）。

**The Real-Command Rule.** 等宽字体里出现的命令、文件名和路径必须在仓库里真实存在，或能照原样运行；变化的部分用尖括号写明（`plans/<id>.json`）。不加 `$ `、`> `、`// `、`#` 之类的伪代码提示符，不用方括号标识（如 `[LoRA: <name>]`）扮演技术感。

**The 11px Floor Rule.** 界面文字不低于 11px，最常见的两个字号是 11px 和 12px；密度靠排布获得，不靠更小的字。

## Layout

单列的工作台布局，内容容器最大宽度 1480px 居中，左右留白 16px（`sm` 以上 24px）。页头、主区、页脚共享同一容器宽度。

- **页头（sticky，z-40）**：三行。地平线色带第一行最小高 56px（品牌、环境分段控件、币安状态胶囊、候选/实盘标签、语言切换、安全簇）；第二行 48px（药丸导航与分析动作）；下方白色交易对条 44px（交易对胶囊横向滚动，右缘 40px 渐隐遮罩；持仓/未实现盈亏胶囊）。页头底部用 1px 发丝线投影分隔。
- **主区**：顶部 20px、底部 40px，模块之间 24px 垂直间距；每个工作台先放下划线子导航，再放内容。
- **驾驶舱首屏**：图表卡片通栏，然后资金费率卡片通栏，再下面三列（委员会、OMS 持仓、CLI 控制台），`lg` 以下折成单列。
- **栅格**：常用的是 `lg` 两列与三列、`md` 四列的指标格；网格间距 24px，卡片内部间距 8-12px。
- **工作流总览（`#/workflow`）**：居中的标题区（标题、一行说明、两个药丸链接），下面是四张卡片的便当布局，用容器查询而不是视口断点决定排布：
  - 便当容器宽 ≥ 1164px：第一行"数据"通栏，插图面板在左、文案在右；第二行"因子研究"与"组合"并排，面板在上、文案在下；第三行"执行与监控"通栏并左右镜像，面板在右。
  - 更窄：单列，每张卡片面板在上、文案在下；390px 宽时不出现横向滚动。
  - 卡片之间 24px，卡片内边距 20px，通栏卡片里面板与文案之间 28px，文案垂直居中。
  - 插图内部尺寸用参考像素乘以 `--c`（`100cqw / 面板参考宽度`），让每块插图整体缩放；文字字号仍以 11px 为下限，面板变窄时先隐藏次要说明（例如脚本名），不缩小字号。
  - 参考宽度：通栏卡片 1164px、半宽卡片 572px（便当在 1164px 断点处的实际卡宽，用来校准卡片排布），插图面板 520px（`--c = 100cqw / 520`，面板宽高比 13:8，插图坐标系 520 × 320）。
  - 每张卡片自身也是一个容器：卡片宽 ≥ 760px 时面板与文案并排（单列的平板宽度也如此，避免出现过大的空面板），更窄时面板在上。
- **卡片内节奏**：内边距 20px，标题行与内容之间用 12px 下内边距加发丝线分隔，键值对行距 10px。

**响应式断点（实际使用）**：Tailwind 默认的 `sm` 640px、`md` 768px、`lg` 1024px、`xl` 1280px、`2xl` 1536px，加一个自定义 1440px。

- `< 640px`：隐藏币安状态胶囊；页头元素换行。
- `< 768px`：环境分段控件换成右侧安全簇里的紧凑下拉框（主网时为危险实底）；隐藏持仓/盈亏胶囊。
- `≥ 1024px`：驾驶舱三列与多数两列/三列网格启用。
- `≥ 1280px`：显示"候选"认证状态标签。
- `≥ 1440px`：页头分析与扫描按钮显示文字，低于此宽度只显示图标（有 `aria-label`）。
- `≥ 1536px`：显示"真实交易"说明标签。

**The Air-Between-Cards Rule.** 模块之间固定 24px，卡片内边距固定 20px；密度在卡片内部解决，卡片之间始终留出空气。

## Elevation & Depth

混合策略：以色调分层为主（雾色画布 → 白色卡片 → 内嵌浅底），阴影只作为柔和的环境光，颜色统一是藏青 rgb(16 36 64)，透明度很低，并且总是向下偏移、带负扩散，形成"拉长而柔和"的影子而不是光晕。页头与交易对条用半透明白加 `backdrop-blur-sm`；弹窗遮罩用 2px 模糊。

### Shadow Vocabulary
- **xs / sm**（`0 1px 2px rgb(16 36 64 / 0.05)`，sm 另加 `0 1px 1px rgb(16 36 64 / 0.03)`）：选中的药丸导航、分段控件选中项、品牌方块。
- **md**（`0 1px 2px rgb(16 36 64 / 0.04), 0 6px 14px -8px rgb(16 36 64 / 0.14)`）：实底动作按钮。
- **lg**（`0 1px 2px rgb(16 36 64 / 0.04), 0 10px 24px -14px rgb(16 36 64 / 0.18)`）：浮层与次级卡片。
- **xl**（`0 1px 2px rgb(16 36 64 / 0.04), 0 14px 32px -22px rgb(16 36 64 / 0.22)`）：标准内容卡片。
- **2xl**（`0 2px 6px rgb(16 36 64 / 0.06), 0 28px 64px -28px rgb(16 36 64 / 0.32)`）：弹窗。
- **inner**（`inset 0 1px 2px rgb(16 36 64 / 0.06)`）：凹陷的输入区。
- **header rule**（`0 1px 0 #e3e9f0`）：sticky 页头底边。

### Named Rules

**The Soft Navy Rule.** 阴影只用藏青色、低透明度、向下偏移；不用黑色阴影，不用发光，不用零模糊的硬偏移阴影。

### Panel Ambient Light（面板环境光）
插图面板里有一层极淡的白色环境光，对应外部规范的"顶角冷光材质与面板漂移高光"，但不着色、不发光：
- 形状：`radial-gradient(38% 42% at 34% 30%, rgb(255 255 255 / 0.95), rgb(255 255 255 / 0) 100%)`，画在比面板四边各大 30% 的伪元素上，位于内容之下，面板 `overflow: hidden` 裁切。
- 漫游：沿 Lissajous 轨迹缓慢移动，x = 6% · sin(2πt / 31s)，y = 5% · sin(2πt / 23s)；两个周期互质，轨迹长时间不重复。用两条独立的缓入缓出往返动画分别驱动水平和垂直位移。
- 只在内嵌浅底的插图面板里使用；卡片、页头和数据表不加环境光。减少动效时静止在初始位置。

## Shapes

圆角分两个家族。**药丸形**（9999px）属于全局控件：页头导航、环境分段控件、状态与安全胶囊、交易对胶囊、页头主按钮、SimBadge、状态点。**柔和矩形**属于内容：卡片 14px，弹窗 20px，卡片内按钮与时间框 8px，小标签与内嵌徽章 6px，搜索输入 14px。边框一律是 1px 发丝线（或 `ring-1`），语义色边框用对应色阶的 800 号浅边。图标全部来自 lucide-react 的线性图标，描边 1.8，常用 14-16px。焦点环是 2px 潮汐蓝描边、2px 偏移、6px 圆角。

**The Pill-Is-Global Rule.** 药丸形表示"作用于整个系统或整个页面"的控件；卡片内部的动作用 8px 圆角矩形。两种形状不要互换。药丸只给全局控件、状态胶囊和 SimBadge；卡片里的标签、插图里的胶囊一律是 6-8px 圆角矩形；不做装饰性药丸（标签云、"NEW"、标题上方的眉题胶囊）。这是外部 Zero-Pill 规范在本系统里的对应：保留药丸，但只让它表达"全局"。

**The Drawn-Not-Pasted Rule.** 图标来自 lucide-react（描边 1.8），插图是内联 SVG（线宽 1.5）加 CSS；不用位图、照片、emoji、Unicode 符号或图标字体充当图标或插图。

## Components

### Buttons
- **Shape:** 页头与全局动作为药丸形（9999px）；卡片内动作为 8px 圆角。
- **Primary（页头）：** 深藏青墨实底（#13243f）配近白墨文字，药丸形，内边距 6px 16px，12px 600 字重，前置 14px 图标，例如"运行分析管线"。忙碌时变为发丝线底、次级墨文字、图标旋转、`cursor-not-allowed`。
- **卡片主操作：** 潮汐蓝实底配近白墨，8px 圆角，上下 8px；当方向为卖出时同一位置换成危险红实底。实底按钮带 md 阴影。
- **Secondary：** 白底加 1px 发丝 ring 的药丸（页头扫描、图层按钮），或卡片内的浅灰底 8px 圆角按钮（"查看全部席位""打开执行台"）；悬停时 ring 升到强边线、底色变浅。
- **Danger：** 危险实底 #bd2b43 配白字，只用于确认弹窗里的最终动作（确认主网、执行熔断）。熔断入口在页头是白底红字红 ring 的药丸；HALTED 时变成绿色实底的"恢复交易"；UNKNOWN 时禁用。
- **Hover / Focus：** 240ms 缓出颜色过渡；焦点为 2px 潮汐蓝描边偏移 2px。

### Chips
- **状态胶囊：** 药丸形，11px 600，语义浅底 + 语义墨 + 语义 800 号 ring（NORMAL 绿、HALTED 红、其他琥珀），前置盾牌图标。
- **交易对胶囊：** 未选中为透明 ring，悬停浅灰底；选中为潮汐浅底加潮汐边线。涨跌幅为 0 或缺失时不显示，价格缺失显示 "--"。
- **小标签：** 6px 圆角、11px、语义浅底与边框，用于多空方向、层级、枚举值；枚举值可以大写，这是数据本身的写法，不是装饰性眉题。

### Cards / Containers
- **Corner Style:** 14px
- **Background:** 工作面白，内部次级区块用内嵌浅底
- **Shadow Strategy:** xl 柔和藏青阴影（见 Elevation & Depth）
- **Border:** 1px 发丝边线
- **Internal Padding:** 20px；标题行底部 12px 内边距加发丝分隔线，左侧 16px 线性图标 + 14px 标题，右侧可放 11px 标签或计数。

### Status Indicators（状态指示）
状态点（6-8px 圆点）、呼吸动画和"实时 / 在线 / 运行中"字样是对系统状态的声明，不是装饰。

**The Bound-Indicator Rule.** 每一个状态指示都由真实的后端状态驱动，并带新鲜度判断：数据过期时降为中性或琥珀，不再呼吸，也不再写"实时"。选中标记静止，用潮汐蓝（它表示选中，见 The One Tide Rule）；插图里的节点圆点和装饰性小圆点静止且为中性灰。这几类都不呼吸、不用绿色。加载中的图标可以用呼吸动画表示"正在等待"，但不能写"实时"。

### Toasts（操作反馈）
**The Real-Result Toast Rule.** Toast 只在一个真实动作完成后出现，内容是这个动作的真实结果（成功、拒绝码、错误原文），并写明下一步怎么做。
- 成功 4 秒后自动消失，用 `role="status"`；失败保留到手动关闭，用 `role="alert"`。
- 出现在触发它的控件附近，不遮挡主网和熔断控件。
- 颜色按语义：成功用涨绿浅底，拒绝和错误用危险红浅底，模拟结果挂 SimBadge。
- 没有动作的阅读页（如工作流总览）不出现 Toast；跳转链接、装饰性点击、尚未返回的请求都不弹"已提交 / 成功"。

### Inputs / Fields
- **Style:** 内嵌浅底、1px 强边线、14px 圆角（搜索框，左侧 16px 搜索图标）或 6px 圆角（多行文本框），12px 文字，占位符为 Ink 4。
- **Focus:** 边框换成潮汐蓝；全局焦点环与光标色同为潮汐蓝。
- **Error / Disabled:** 错误信息以 12px 危险红文字出现在输入下方并带 `role="alert"`；禁用按钮降到 40% 不透明并显示禁止光标。

**The Empty-Input Rule.** 会写入后端、触发评估或派发任务的表单不预填示例值或示例编号（如观测值 10.5、`HR-C1`、`ART-ONNX-FUNDING-V1`）：数值输入为空并用占位符说明要填什么；选择框的首项是"请选择 …"，没有可选项时写明"暂无 …"；必填项没填齐时提交按钮禁用。选项只来自后端返回的真实列表，加载后可以自动选中第一项。

### Navigation
- **页头药丸导航：** 13px 500，前置 16px 图标（描边 1.8）；未选中为次级墨，悬停变深墨并出现半透明白底；选中为白色工作面、深墨文字、sm 阴影、发丝 ring，图标变潮汐蓝。窄屏时横向滚动。
- **工作台子导航：** 下划线标签行，底部发丝线；选中为深墨 600 字重，图标潮汐蓝，底部 2px 潮汐实底圆头下划线。刻意比页头导航安静，两级不竞争。
- **环境分段控件：** 半透明白底药丸容器内三个药丸：纸面（中性）、Binance Demo（琥珀）、主网（未选中即为红字，选中为危险实底白字）。选择主网必须经过确认弹窗。`md` 以下换成紧凑下拉框。
- **语言切换：** 页头内的药丸形简体中文 / English 切换。

### Modals
遮罩 + 2px 模糊；弹窗白底、20px 圆角、2xl 阴影、24px 内边距、最大宽 448px（目录弹窗 672px，最高 85vh）。ring 颜色表达后果：主网与熔断为红，紧急平仓为琥珀，普通为发丝线。操作区右对齐，取消在左，最终动作在右。熔断与恢复必须填写原因后才能提交。

### Empty and Error States
图表无蜡烛时显示琥珀色 14px 标题，下方用 `font-code` 11px 显示原始错误；市场状态板不可用时显示警示图标、"不可用"标题和以 `font-code` 呈现的后端原因（错误为红，后端声明不可用为琥珀）；空持仓显示居中的 12px 次级墨说明。说明文本限宽 72ch。

### Workflow Overview（工作流总览）
主线的阅读页，只读。结构、内容与动效如下，文案见 `frontend/src/i18n/messages/overview.ts`。

- **标题区**：Overview Title 两行居中（"SigForge. 从数据到执行，/ 每一步都可核对"），下方一行 12px 次级墨说明"研究结论永远不直接授权下单。"，再下方两个药丸链接：主链接深墨实底"进入工作台 →"（交易驾驶舱），次链接白底发丝 ring"治理与审计"。它们是全局跳转，所以用药丸形。标题上方不加眉题。
- **卡片**：白底、1px 发丝边线、14px 圆角、xl 柔和藏青阴影、20px 内边距。标题行是 16px 线性图标加 18px Headline；下面一句 12px 说明（限宽 72ch）；三条要点用"阶段.序号"编号（1.1、1.2、1.3，11px 表格数字、Ink 4），编号表达它在主线上的位置；最后是一个 8px 圆角的浅灰卡片链接按钮（发丝线底、深墨字、右箭头），跳到对应工作台。
- **插图面板**：内嵌浅底、1px 发丝边线、10px 圆角，固定宽高比，内部一层极淡的白色径向高光。线条 1.5px，用 Ink 3、静默实底和强边线；潮汐蓝不用于插图。面板里的胶囊沿用语义：Demo 环境琥珀、主网危险红、模拟内容挂 SimBadge、状态 PASS 绿 / INSUFFICIENT 琥珀 / NOT_RUN 中性。等宽字体只出现在脚本名、文件名和假设编号上。面板对读屏是一张带说明文字的图（`role="img"` + `aria-label`），里面的"按钮"只是插图，不可点击。
  - 数据：四个节点围成菱形循环（归档同步 `sync_binance_vision.py`、日线与指数 `build_crypto_index.py`、因子面板 `build_index_panels.py`、来源健康 `probe_source_health.py`），中心一个标注 `daily_bars.db` 的圆环。
  - 因子研究：假设选择框（`H-LOWVOL-1W`）、一条深墨"按预注册口径评估 →"插图条、几行检验标准，数值一律 "--"，底部是状态词汇图例。
  - 组合：向右上的三级阶梯（模拟环境 · 第 0 级，挂 SimBadge；主网 · 第 1 级；主网 · 第 2 级），不标金额，下方三枚策略胶囊（S1 低波动、S2 趋势、S4 新合约事件）。
  - 执行与监控：三条堆叠的运行行（Binance Demo 与主网的无人值守调仓、止损监控每 5 分钟），一枚中性"签字范围内"胶囊，一行等宽的记录链 `plans/<id>.json → ledger.jsonl → 交易所回执`。
- **动效**：全页只有一次入场。
  - 标题按短语依次上浮（中文不按单词切分：品牌词、前半句、后半句、说明、按钮组），间隔 90ms。
  - 卡片在进入视口时淡入并上移 8px，320ms 缓出，彼此间隔 90ms，只播放一次（IntersectionObserver 加 Web Animations）；已在首屏的卡片在首帧之前开始，默认状态始终可见。
  - 卡片显现时插图线条描绘一次（1.2 秒）。
  - 面板环境光按 Elevation & Depth 的 Lissajous 公式漫游。
  - 悬停时卡片边线升到强边线，链接按钮按 Buttons 的悬停规则变化。悬停样式只写在 `@media (hover: hover)` 下（Tailwind 4 的 `hover:` 变体默认如此），触屏点按后不会粘住悬停态。
  - 减少动效（`prefers-reduced-motion: reduce`）时不播放入场、描线和漫游，所有元素直接以最终状态显示。
- **与外部规范的对应**：
  - Environments → 数据：菱形回路保留，四个节点换成真实的四个脚本；中心用标注 `daily_bars.db` 的圆环代替十字准星 ×。
  - Evaluations → 因子研究：模型选择器换成假设选择框；EVALUATE 操作条换成"按预注册口径评估"插图条；基准增益矩阵换成数值为 "--" 的检验行和状态词汇图例。
  - Hosted Training → 组合：锯齿 Reward 曲线和"Step 8.8k, +1.82 ΔR"检查点违反 The Illustration-Is-Not-Data Rule，换成不标金额的资金阶梯。
  - Inference → 执行与监控：机架集群状态和内存条属于虚构遥测（The Bound-Indicator Rule），`[LoRA: <name>]` 属于伪代码标识（The Real-Command Rule），换成运行行和"签字范围内"胶囊。

**The Illustration-Is-Not-Data Rule.** 插图不是数据：不画收益曲线、资金曲线、胜率或任何业绩数字；插图里的数值要么是系统的真实常量（如"每 5 分钟"），要么是中性色的 "--"；插图不挂真实的检验结论。

### SimBadge
鸢尾浅底、鸢尾墨、鸢尾边线 ring 的药丸，11px 600，前置 12px 烧瓶图标，默认文字为"模拟"。凡是纸面、沙盒、未认证账户或模型生成的数据块都要挂它。

### Risk-Weather Horizon（签名组件）
页头的地平线色带是一个从上到下的三段渐变（顶色 → 62% 处中间色 → 94% 白），顶色与中间色是用 `@property` 注册的颜色变量，因此天气切换时以 1.6 秒缓出平滑过渡。天气由后端安全状态决定：NORMAL 为晴（#cfe0f5 → #e6effb），HALTED 为黄昏（#f1cfd7 → #fbe9ed），UNKNOWN 为灰暖（#e7e2d6 → #f4f1ea），其他状态为薄霾（#f3e1bd → #faf1df）。方向合同写的是 UNKNOWN 归入琥珀薄霾，构建给了 UNKNOWN 一个独立的灰暖天气，以区分"已知降级"与"状态未知"；以构建为准。色带上的控件用半透明白底（55-70%）加白色 ring，让天空透过来。

状态点（API 在线、币安连接中）以 4 秒周期呼吸（不透明度 1 → 0.55，缩放 1 → 0.86）；`animate-pulse` 与 `animate-ping` 都被重定向到这个呼吸动画，全站没有闪烁。`prefers-reduced-motion` 下所有动画与过渡缩到 0.01ms，只保留加载旋转。

## Do's and Don'ts

### Do:
- **Do** 在新代码里使用语义 token（`bg-surface`、`border-line`、`text-ink-3`、`text-tide`、`text-up`、`text-down`、`text-warn`、`text-sim`）；只在与周边遗留代码一致时写角色色阶类名，并按"950-900 底、800-700 线、600-500 实底、400-100 墨"去读它们。
- **Do** 让潮汐蓝（#1b58aa）只承担选中态与主要动作。
- **Do** 给所有模拟、沙盒、纸面、fixture 与模型建议内容加 SimBadge，并用鸢尾紫区分。
- **Do** 用绿表示涨/多/正盈亏，红表示跌/空/负盈亏，琥珀只表示警示。
- **Do** 缺失值显示中性色的 "--"；UNKNOWN、INSUFFICIENT、NOT_RUN 用中性或琥珀，不用通过色。
- **Do** 让全局控件用药丸形，卡片内动作用 8px 圆角，卡片用 14px，弹窗用 20px。
- **Do** 卡片使用白底、1px 发丝边线、xl 柔和藏青阴影、20px 内边距，模块之间 24px。
- **Do** 数据用 Inter 的表格数字；代码、命令、原始错误用 `font-code`（JetBrains Mono）。
- **Do** 状态点用 4 秒呼吸动画，过渡用 240ms 缓出，并保留减少动效的降级。
- **Do** 让触及资金、授权与审批的动作经过确认弹窗，主网在任何状态下都读作危险红。
- **Do** 在工作流总览里只用真实常量或 "--" 作为插图数值，链接只跳到真实存在的工作台。
- **Do** 让每个状态点和"实时"字样绑定真实的后端状态与新鲜度；让每条等宽命令和文件名在仓库里真实存在。
- **Do** 只在真实动作返回后弹 Toast，写清结果和下一步。

### Don't:
- **Don't** 引入深色主题、近黑玻璃、霓虹青或发光边框；这是论点明确拒绝的品类默认样式。
- **Don't** 把鸢尾紫用在执行真相（真实持仓、成交、余额）上。
- **Don't** 用红或绿给缺失值、未知值或中性状态上色。
- **Don't** 把 `font-mono` 当等宽字体用来制造"终端感"；它渲染的是 Inter。
- **Don't** 使用黑色阴影、发光阴影或零模糊的硬偏移阴影。
- **Don't** 使用闪烁或快速脉冲表示状态；`animate-pulse`/`animate-ping` 已被重定向为呼吸。
- **Don't** 让界面文字低于 11px。
- **Don't** 复制 calm.com 的摄影、插画、云图、品牌蓝色板或营销页结构；只翻译它的空气感、天空渐变、药丸控件、柔和阴影与呼吸节奏。
- **Don't** 在卡片标题上方加装饰性的大写眉题或小标题；标题行就是图标加标题。
- **Don't** 在工作流总览放任何下单、批准或改变风险的控件，也不要用衬线体、斜体强调、全大写等宽按钮或近黑底去"做出实验室感"。
- **Don't** 画虚构的遥测：常亮或呼吸的"在线"点、机架和内存条、没有数据来源的进度条。
- **Don't** 用 `$`、`>`、`//`、方括号标识之类的伪代码前缀装饰文字，也不要用 emoji 或 Unicode 符号代替图标。
