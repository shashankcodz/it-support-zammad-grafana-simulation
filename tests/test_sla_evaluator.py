"""Unit tests for SLA policy evaluation."""

import pytest

from src.sla_evaluator import evaluate_sla, get_policy


def test_p1_sla_passes_within_thresholds() -> None:
    result = evaluate_sla("P1 - Critical", first_response_min=8.0, resolution_min=45.0)
    assert result.frt_target_min == 15.0
    assert result.res_target_min == 60.0
    assert result.frt_met is True
    assert result.res_met is True
    assert result.compliant is True


def test_p1_sla_breaches_when_resolution_exceeds_60() -> None:
    result = evaluate_sla("P1 - Critical", first_response_min=10.0, resolution_min=72.0)
    assert result.frt_met is True
    assert result.res_met is False
    assert result.compliant is False


def test_unknown_priority_raises() -> None:
    with pytest.raises(ValueError):
        get_policy("P0 - Imaginary")
