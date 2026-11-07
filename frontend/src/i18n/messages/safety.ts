import { defineMessages } from '../define';

// Fail-closed guard messages shared by several views. The zh text is also the
// canonical wording re-exported from utils/safety.ts.
export default defineMessages(
  {
    mainnetExternalOnly:
      '主网下单只能经后端 POST /trade（API key + 生产执行授权 + HITL；CLI：sf trade / sf trade-confirm）执行，前端不派发主网订单。',
    promotionExternalOnly: '前端不执行晋级：晋级须经 sf alpha-lifecycle 门禁与人工批准。',
  },
  {
    mainnetExternalOnly:
      'Mainnet orders can only be placed through the backend POST /trade (API key + production execution authority + HITL; CLI: sf trade / sf trade-confirm). The frontend never dispatches mainnet orders.',
    promotionExternalOnly:
      'The frontend does not promote: promotion requires the sf alpha-lifecycle gates and human approval.',
  },
);
