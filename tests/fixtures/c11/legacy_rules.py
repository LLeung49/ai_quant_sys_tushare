from enum import Enum
from collections.abc import Iterable, Mapping
from typing import Any
from dataclasses import dataclass

# Fixed legacy pure rules: bb0f96d493f6634a08a21750d96bcdd606231926
"""State and playbook vocabulary for sector opportunity snapshots."""



class _StringEnum(str, Enum):
    pass


class OpportunityState(_StringEnum):
    TREND_REINFORCED = "trend_reinforced"
    TREND_CONTINUE = "trend_continue"
    TREND_CONFLICT = "trend_conflict"
    RECOVERY_EARLY = "recovery_early"
    RECOVERY_CONFIRMING = "recovery_confirming"
    RECOVERY_CONFIRMED = "recovery_confirmed"
    REPAIR_WATCH = "repair_watch"
    COOLING_WATCH = "cooling_watch"
    RISK_REDUCE = "risk_reduce"
    AVOID = "avoid"
    NEUTRAL = "neutral"


class Playbook(_StringEnum):
    TREND_FOLLOW = "trend_follow"
    REPAIR_PROBE = "repair_probe"
    EARLY_REPAIR = "early_repair"
    HOLD_ONLY = "hold_only"
    RISK_REDUCE = "risk_reduce"
    AVOID = "avoid"
    OBSERVE = "observe"


"""Normalize independent v2 labels into a direction without scoring them."""



POSITIVE_LABELS = frozenset({"pulse_up", "extreme_up", "limit_cluster", "short_rebound_candidate"})
NEGATIVE_LABELS = frozenset({"pulse_down", "extreme_down", "limit_panic", "short_breakdown_candidate"})
NEUTRAL_LABELS = frozenset({"volume_spike"})


def parse_short_term_labels(value: str | Iterable[str] | None) -> set[str]:
    if value is None:
        return set()
    if isinstance(value, str):
        return {label.strip() for label in value.split(",") if label.strip()}
    return {str(label).strip() for label in value if str(label).strip()}


def classify_short_term_direction(labels: str | Iterable[str] | None) -> str:
    normalized = parse_short_term_labels(labels)
    has_positive = bool(normalized & POSITIVE_LABELS)
    has_negative = bool(normalized & NEGATIVE_LABELS)
    if has_positive and has_negative:
        return "mixed"
    if has_positive:
        return "positive"
    if has_negative:
        return "negative"
    if normalized & NEUTRAL_LABELS:
        return "neutral"
    return "none"


"""Risk-first mapping from v1 lifecycle context and v2 direction to Opportunity."""




class DataQualityError(ValueError):
    """Upstream data failed the gate and must not produce a candidate snapshot."""


def classify_opportunity(v1: Mapping[str, Any], short_term_direction: str) -> OpportunityState:
    """Classify a v1-owned sector using independently normalized v2 evidence."""
    if not bool(v1.get("score_eligible", False)):
        raise DataQualityError("v1 score_eligible must be true before downstream calculation")

    lifecycle_state = str(v1.get("lifecycle_state") or "neutral")
    phase_confirmed = str(v1.get("phase_confirmed") or "neutral")
    negative_or_mixed = short_term_direction in {"negative", "mixed"}

    if lifecycle_state == "exit" or phase_confirmed == "accel_down":
        return OpportunityState.AVOID
    if lifecycle_state in {"divergence", "crowded"}:
        return OpportunityState.RISK_REDUCE if negative_or_mixed else OpportunityState.COOLING_WATCH
    if lifecycle_state == "trending":
        if negative_or_mixed:
            return OpportunityState.TREND_CONFLICT
        if short_term_direction == "positive":
            return OpportunityState.TREND_REINFORCED
        return OpportunityState.TREND_CONTINUE
    if lifecycle_state == "emerging" or phase_confirmed == "reversal_confirmed":
        if negative_or_mixed:
            return OpportunityState.REPAIR_WATCH
        if short_term_direction == "positive":
            return OpportunityState.RECOVERY_CONFIRMING
        return OpportunityState.RECOVERY_CONFIRMED
    if lifecycle_state == "repair":
        return OpportunityState.RECOVERY_EARLY if short_term_direction == "positive" else OpportunityState.REPAIR_WATCH
    return OpportunityState.NEUTRAL


"""Auditable categorical evidence for Sector Opportunity, never return forecasts."""




@dataclass(frozen=True)
class OpportunityEvidence:
    support_count: int
    conflict_count: int
    confidence_level: str
    primary_reason: str
    reasons: tuple[str, ...]
    risk_flags: tuple[str, ...]


_PLAYBOOKS = {
    OpportunityState.TREND_REINFORCED: Playbook.TREND_FOLLOW,
    OpportunityState.TREND_CONTINUE: Playbook.TREND_FOLLOW,
    OpportunityState.TREND_CONFLICT: Playbook.HOLD_ONLY,
    OpportunityState.RECOVERY_EARLY: Playbook.EARLY_REPAIR,
    OpportunityState.RECOVERY_CONFIRMING: Playbook.REPAIR_PROBE,
    OpportunityState.RECOVERY_CONFIRMED: Playbook.REPAIR_PROBE,
    OpportunityState.REPAIR_WATCH: Playbook.OBSERVE,
    OpportunityState.COOLING_WATCH: Playbook.HOLD_ONLY,
    OpportunityState.RISK_REDUCE: Playbook.RISK_REDUCE,
    OpportunityState.AVOID: Playbook.AVOID,
    OpportunityState.NEUTRAL: Playbook.OBSERVE,
}


def map_playbook(state: OpportunityState) -> Playbook:
    return _PLAYBOOKS[state]


def build_evidence(
    v1: Mapping[str, Any], short_term_direction: str, state: OpportunityState,
) -> OpportunityEvidence:
    reasons: list[str] = []
    risk_flags: list[str] = []
    support_count = 0
    lifecycle_state = str(v1.get("lifecycle_state") or "neutral")
    phase_confidence = v1.get("phase_confidence")

    if phase_confidence is not None and float(phase_confidence) >= 0.60:
        support_count += 1
        reasons.append("phase_confidence>=0.60")
    if (participation := v1.get("participation_score")) is not None and float(participation) > 0:
        support_count += 1
        reasons.append("participation_score>0")
    if (rank_change := v1.get("rank_change_5d")) is not None and float(rank_change) > 0:
        support_count += 1
        reasons.append("rank_change_5d>0")

    aligned = (
        short_term_direction == "positive"
        and state in {OpportunityState.TREND_REINFORCED, OpportunityState.RECOVERY_EARLY, OpportunityState.RECOVERY_CONFIRMING}
    )
    if aligned:
        support_count += 1
        reasons.append("short_term_direction=positive")

    conflict = short_term_direction == "mixed" or (
        short_term_direction == "negative"
        and state in {OpportunityState.TREND_CONFLICT, OpportunityState.REPAIR_WATCH, OpportunityState.RISK_REDUCE}
    )
    if conflict:
        reasons.append(f"short_term_direction={short_term_direction}")
        if lifecycle_state in {"emerging", "repair"} and state is OpportunityState.REPAIR_WATCH:
            risk_flags.append("recovery_negative_short_term")
        else:
            risk_flags.append("short_term_conflict")

    conflict_count = int(conflict)
    confidence_level = "low" if conflict_count else "high" if support_count >= 3 else "medium"
    primary_reason = reasons[0] if reasons else f"lifecycle_state={lifecycle_state}"
    return OpportunityEvidence(
        support_count, conflict_count, confidence_level, primary_reason, tuple(reasons), tuple(risk_flags),
    )
