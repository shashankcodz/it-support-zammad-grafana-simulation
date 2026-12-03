"""SLA target definitions and compliance evaluation."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SLAPolicy:
    """Service-Level Agreement thresholds in minutes."""

    name: str
    priority_label: str
    zammad_priority_name: str
    priority_rank: int  # 1 = highest urgency
    first_response_minutes: int
    update_minutes: int
    solution_minutes: int


SLA_POLICIES: dict[str, SLAPolicy] = {
    "P1 - Critical": SLAPolicy(
        name="P1-Critical-SLA",
        priority_label="P1 - Critical",
        zammad_priority_name="4 critical",
        priority_rank=1,
        first_response_minutes=15,
        update_minutes=30,
        solution_minutes=60,
    ),
    "P2 - High": SLAPolicy(
        name="P2-High-SLA",
        priority_label="P2 - High",
        zammad_priority_name="3 high",
        priority_rank=2,
        first_response_minutes=30,
        update_minutes=90,
        solution_minutes=180,
    ),
    "P3 - Normal": SLAPolicy(
        name="P3-Normal-SLA",
        priority_label="P3 - Normal",
        zammad_priority_name="2 normal",
        priority_rank=3,
        first_response_minutes=120,
        update_minutes=240,
        solution_minutes=480,
    ),
    "P4 - Low": SLAPolicy(
        name="P4-Low-SLA",
        priority_label="P4 - Low",
        zammad_priority_name="1 low",
        priority_rank=4,
        first_response_minutes=240,
        update_minutes=720,
        solution_minutes=1440,
    ),
}


@dataclass(frozen=True)
class SLACheckResult:
    """Compliance evaluation for a single ticket."""

    frt_target_min: float
    res_target_min: float
    frt_met: bool
    res_met: bool
    compliant: bool


def get_policy(priority_label: str) -> SLAPolicy:
    """Look up the SLA policy for a canonical priority label."""
    if priority_label not in SLA_POLICIES:
        raise ValueError(f"Unknown priority label: {priority_label}")
    return SLA_POLICIES[priority_label]


def evaluate_sla(
    priority_label: str,
    first_response_min: float,
    resolution_min: float,
) -> SLACheckResult:
    """Determine whether first-response and resolution times meet the SLA."""
    policy = get_policy(priority_label)
    frt_met = first_response_min <= policy.first_response_minutes
    res_met = resolution_min <= policy.solution_minutes
    return SLACheckResult(
        frt_target_min=float(policy.first_response_minutes),
        res_target_min=float(policy.solution_minutes),
        frt_met=frt_met,
        res_met=res_met,
        compliant=frt_met and res_met,
    )
