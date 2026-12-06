"""Map versioned research settings onto the snapshot policy. No measured results."""

from __future__ import annotations

from decimal import Decimal

from app.application.research_snapshot import EligibilityPolicy
from app.config.settings import ResearchSettings, Settings
from app.database.models.base import RAO_PER_TAO


def eligibility_from_settings(settings: Settings | ResearchSettings, *, immunity_blocks: int | None = None) -> EligibilityPolicy:
    research = settings if isinstance(settings, ResearchSettings) else settings.research
    return EligibilityPolicy(
        version=research.eligibility_version,
        min_reserve_rao=int(research.min_reserve_tao * RAO_PER_TAO),
        min_age_blocks=research.min_age_blocks,
        max_round_trip_impact=Decimal(research.max_round_trip_impact),
        reference_size_rao=int(research.reference_size_tao * RAO_PER_TAO),
        deregistration_risk_excludes=research.deregistration_risk_excludes,
        near_bottom_count=research.near_bottom_count,
        shortlist_cap=research.shortlist_cap,
        immunity_blocks=immunity_blocks,
    )
