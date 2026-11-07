---
version: 1
slug: "frontend-src-app-tsx"
primary_target: "frontend/src/App.tsx"
related_targets: ["frontend/src/components"]
---

# SigForge workbench shell (all five workbenches)

Scope: the whole React frontend (frontend/src), one shell and every workbench view. Mode: Operate.
Audience and job: the owner, alone, on a desktop for long sessions: read market, account, research and risk state; approve or refuse deliberately.
Constraints: display layer only; no change to API calls, payloads, data semantics, enums or trading permissions. Up = green, down = red. zh-CN default, en switchable. Light theme primary (owner, 2026-11-07). Reference pinned by the owner: calm.com, translated, not copied.

## Direction contract

THESIS: A trading terminal you can sit with all day: still, clear air over precise instruments. Refuses the category default of near-black glass, neon cyan and glowing edges.

OWN-WORLD: Cool mist ground (#f1f4f8), white working surfaces with hairline navy-grey borders and soft long shadows, deep navy ink, one tide-blue accent for selection and primary action, iris reserved for anything simulated or sandboxed, green/red only for direction and P&L, amber only for caution. Inter at workhorse sizes with tabular numerals; mono only for code. Pill-shaped primary controls and segmented navigation, 14px cards, breathing (4s) status motion.

STORY: The owner sees at a glance whether the system is safe, what the market and accounts are doing, and what needs a human decision; nothing simulated can be mistaken for truth.

FIRST VIEWPORT: Header = horizon band (risk weather) with brand, language, environment segmented control, Binance status pill, safety badge and kill switch on the right; symbol ticker row; pill workbench navigation. Below: chart card full width, then funding card, then a three-column row (council, OMS positions, console). Primary action in the header: run analysis (ink pill).

FORM: Owner-pinned calm.com translation; signature move = risk-weather horizon: the header sky band takes its hue from the backend safety state (clear blue NORMAL, amber haze DEGRADED/UNKNOWN, rose dusk HALTED) and status dots breathe on a 4s cycle instead of blinking. seed:41258850808b9a0a (roll recorded for provenance; the owner-pinned calm.com direction stands)

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
