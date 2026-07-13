# SigForge CLI 超短别名 — 在 PowerShell 配置中 dot-source 本文件：
#   . D:\SigForge\scripts\sf-aliases.ps1
#
# 前提：已 pip install -e . 且 venv 激活（或 sf 在 PATH 中）

$ErrorActionPreference = "Stop"

function sf  { & (Get-Command sf -ErrorAction Stop).Source @args }
function sfs { sf serve @args }
function sfw { sf watch @args }
function sfa { sf analyze @args }
function sfb { sf brief @args }
function sft { sf trade @args }
function sfp { sf paper @args }
function sfi { sf ingest @args }
function sfd { sf admin doctor @args }
function sfg { sf admin ops-gate @args }
function sfr { sf admin alpha-report @args }
function sfh { sf admin freqtrade-health @args }
function sfst { sf status @args }
function sfon { sf start @args }
function sfoff { sf stop @args }

Write-Host @"
SigForge 别名已加载（sf 为主入口，以下可省略 admin/长命令）:

  sfst / sfs / sfon / sfoff   状态 / serve / 一键启动 / 停止
  sfa BTC/USDT                analyze
  sfb BTC/USDT ETH/USDT       brief
  sft BTC/USDT --confirm      trade
  sfi                         fill-ingest
  sfr / sfg / sfd / sfh       alpha-report / ops-gate / doctor / ft-health

完整命令仍用: sf <任意 sig-forge 子命令>
"@
