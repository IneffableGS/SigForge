from sigforge.governance.checks.frozen_zone_integrity import FrozenZoneIntegrityCheck
from sigforge.governance.checks.config_invariant import ConfigInvariantCheck
from sigforge.governance.checks.bootstrap_measurement import BootstrapMeasurementCheck
from sigforge.governance.checks.futures_measurement import FuturesMeasurementCheck
from sigforge.governance.checks.architecture_boundary import ArchitectureBoundaryCheck
from sigforge.governance.checks.coverage_enforcement import CoverageEnforcementCheck
from sigforge.governance.checks.dead_code_report import DeadCodeReportCheck
from sigforge.governance.checks.governance_state import GovernanceStateCheck
from sigforge.governance.checks.security_boundary import SecurityBoundaryCheck
from sigforge.governance.checks.trend_report import TrendReportCheck
from sigforge.governance.runner import register

register(FrozenZoneIntegrityCheck())
register(SecurityBoundaryCheck())
register(GovernanceStateCheck())
register(ConfigInvariantCheck())
register(BootstrapMeasurementCheck())
register(FuturesMeasurementCheck())
register(ArchitectureBoundaryCheck())
register(CoverageEnforcementCheck())
register(DeadCodeReportCheck())
register(TrendReportCheck())
