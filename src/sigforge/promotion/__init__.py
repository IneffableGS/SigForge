"""Research -> Production promotion & validation control plane (Sprint 7)."""

from sigforge.promotion.gate import (
    FileEvidenceProvider,
    promote,
    validate_promotion,
)
from sigforge.promotion.registry import (
    PromotionRecord,
    PromotionRegistry,
)
from sigforge.promotion.stages import (
    PROMOTION_STAGES,
    required_evidence,
    stage_index,
    stage_requires_human,
)

__all__ = [
    "FileEvidenceProvider",
    "PROMOTION_STAGES",
    "PromotionRecord",
    "PromotionRegistry",
    "promote",
    "required_evidence",
    "stage_index",
    "stage_requires_human",
    "validate_promotion",
]
