from sigforge.governance.checks.frozen_zone_integrity import FrozenZoneIntegrityCheck
from sigforge.governance.checks.config_invariant import ConfigInvariantCheck
from sigforge.governance.checks.architecture_boundary import ArchitectureBoundaryCheck
from sigforge.governance.checks.governance_state import GovernanceStateCheck
from sigforge.governance.checks.security_boundary import SecurityBoundaryCheck
from sigforge.governance.runner import register

register(FrozenZoneIntegrityCheck())
register(SecurityBoundaryCheck())
register(GovernanceStateCheck())
register(ConfigInvariantCheck())
register(ArchitectureBoundaryCheck())
