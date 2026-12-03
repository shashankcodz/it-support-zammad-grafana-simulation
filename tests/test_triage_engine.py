"""Unit tests for the automated Python ticket triage engine."""

from src.triage_engine import TriageEngine


def test_classifies_critical_network_outage() -> None:
    engine = TriageEngine()
    res = engine.triage(
        "Complete outage: corporate VPN gateway unreachable for entire office (VPN-404)",
        "Cisco AnyConnect tunnels failing across all users. Production down.",
    )
    assert res.predicted_category == "network_vpn"
    assert res.predicted_group == "L2-Network-Infra"
    assert res.predicted_priority == "P1 - Critical"
    assert res.zammad_priority_name == "4 critical"
    assert "auto-triaged" in res.tags
    assert res.confidence >= 0.85


def test_classifies_security_phishing_high_priority() -> None:
    engine = TriageEngine()
    res = engine.triage(
        "Phishing campaign targeting CFO and finance team (INC-912)",
        "Multiple users received a spoofed email with credential harvest link.",
    )
    assert res.predicted_category == "security_incident"
    assert res.predicted_group == "L2-Endpoint-Security"
    assert res.predicted_priority in ("P1 - Critical", "P2 - High")
    assert "Runbook SEC-01" in res.triage_note


def test_classifies_identity_sso_issue() -> None:
    engine = TriageEngine()
    res = engine.triage(
        "VP locked out after MFA device reset (MFA-201)",
        "Executive cannot complete Okta MFA push after phone replacement. Urgent access needed.",
    )
    assert res.predicted_category == "identity_access"
    assert res.predicted_group == "L3-Cloud-Identity"
    assert res.predicted_priority == "P2 - High"


def test_classifies_low_urgency_hardware_request() -> None:
    engine = TriageEngine()
    res = engine.triage(
        "Request spare keyboard and headset replacement (ERR-108)",
        "Looking for a spare ergonomic keyboard and USB headset. Low priority, no rush next week.",
    )
    assert res.predicted_category == "endpoint_hardware"
    assert res.predicted_group == "L1-Service-Desk"
    assert res.predicted_priority == "P4 - Low"
