// Aggregates every namespace into one catalog per language.
// To add a namespace: create `<name>.ts` with `defineMessages(zh, en)` and register it here.
import common from './common';
import safety from './safety';
import app from './app';
import header from './header';
import sourceHealth from './sourceHealth';
import alerts from './alerts';
import console from './console';
import attribution from './attribution';
import audit from './audit';
import literature from './literature';
import experimental from './experimental';
import tradingView from './tradingView';
import screening from './screening';
import pipeline from './pipeline';
import council from './council';
import evidence from './evidence';
import settings from './settings';
import models from './models';
import chart from './chart';
import execAccount from './execAccount';
import execDesk from './execDesk';
import execApi from './execApi';
import execSections from './execSections';
import runtime from './runtime';
import overview from './overview';
import pager from './pager';
import market from './market';
import flow from './flow';
import desk from './desk';
import channels from './channels';
import factors from './factors';
import discovery from './discovery';
import proposals from './proposals';
import validation from './validation';
import hypotheses from './hypotheses';
import runs from './runs';
import specs from './specs';
import mxruns from './mxruns';
import mining from './mining';
import experiments from './experiments';
import backtests from './backtests';
import indicators from './indicators';
import intraday from './intraday';
import sequence from './sequence';
import researchDiagnostics from './researchDiagnostics';
import gianlucaWave from './gianlucaWave';
import viz from './viz';
import workbench from './workbench';
import strategyBuilder from './strategyBuilder';
import changelog from './changelog';
import multifactor from './multifactor';
import csMaptWorkbench from './csMaptWorkbench';

const namespaces = {
  common,
  safety,
  app,
  header,
  sourceHealth,
  alerts,
  console,
  attribution,
  audit,
  literature,
  experimental,
  tradingView,
  screening,
  pipeline,
  council,
  evidence,
  settings,
  models,
  chart,
  execAccount,
  execDesk,
  execApi,
  execSections,
  runtime,
  overview,
  pager,
  market,
  flow,
  desk,
  channels,
  factors,
  discovery,
  proposals,
  validation,
  hypotheses,
  runs,
  specs,
  mxruns,
  mining,
  experiments,
  backtests,
  indicators,
  intraday,
  sequence,
  researchDiagnostics,
  gianlucaWave,
  viz,
  workbench,
  strategyBuilder,
  changelog,
  multifactor,
  csMaptWorkbench,
};

type Namespaces = typeof namespaces;
export type Catalog = { [K in keyof Namespaces]: Namespaces[K]['zh'] };

function pick(lang: 'zh' | 'en'): Catalog {
  const out = {} as Record<string, unknown>;
  for (const [name, pair] of Object.entries(namespaces)) out[name] = pair[lang];
  return out as Catalog;
}

export const catalogs: Record<'zh-CN' | 'en', Catalog> = {
  'zh-CN': pick('zh'),
  en: pick('en'),
};
