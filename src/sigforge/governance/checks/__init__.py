from sigforge.governance.checks.frozen_zone_integrity import FrozenZoneIntegrityCheck
from sigforge.governance.runner import register

register(FrozenZoneIntegrityCheck())
