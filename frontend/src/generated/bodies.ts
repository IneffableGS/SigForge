// Request-body types derived from the backend OpenAPI schema (see openapi.d.ts).
import type { components } from './openapi';

export type KillSwitchBody = components['schemas']['KillSwitchBody'];
export type IssueProductionAuthorizationBody = components['schemas']['IssueProductionAuthorizationBody'];
export type RevokeProductionAuthorizationBody = components['schemas']['RevokeProductionAuthorizationBody'];
export type EvaluateProductionEligibilityBody = components['schemas']['EvaluateProductionEligibilityBody'];
export type RiskScopeBody = components['schemas']['RiskScopeBody'];
