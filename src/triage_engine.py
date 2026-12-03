"""Automated IT support ticket classification, prioritization, and routing engine."""

from __future__ import annotations

import re
from dataclasses import dataclass

from src.sla_evaluator import get_policy


@dataclass(frozen=True)
class CategoryRule:
    """Weighted keyword/regex specification for a support category."""

    category: str
    target_group: str
    base_urgency: float
    keywords: dict[str, float]
    runbook_hint: str


CATEGORY_RULES: tuple[CategoryRule, ...] = (
    CategoryRule(
        category="security_incident",
        target_group="L2-Endpoint-Security",
        base_urgency=2.2,
        keywords={
            "phishing": 3.5,
            "ransomware": 4.5,
            "malware": 4.0,
            "suspicious email": 3.2,
            "credential harvest": 4.0,
            "edr alert": 3.8,
            "defender": 2.4,
            "compromised": 4.0,
            "unauthorized login": 3.6,
            "malware quarantine": 3.5,
            "usb": 1.6,
            "bitlocker": 2.1,
            "spoofed": 3.0,
            "ioc": 2.8,
        },
        runbook_hint="Runbook SEC-01: Isolate endpoint in EDR, inspect sign-in telemetry, revoke active sessions.",
    ),
    CategoryRule(
        category="network_vpn",
        target_group="L2-Network-Infra",
        base_urgency=1.8,
        keywords={
            "vpn": 3.2,
            "cisco anyconnect": 3.5,
            "wireguard": 3.4,
            "wifi": 2.6,
            "wi-fi": 2.6,
            "dns": 3.1,
            "dhcp": 3.2,
            "switch": 3.5,
            "firewall": 3.4,
            "packet loss": 3.0,
            "latency": 2.5,
            "vlan": 3.0,
            "gateway": 2.9,
            "subnet": 2.8,
            "unreachable": 2.3,
            "network outage": 4.0,
        },
        runbook_hint="Runbook NET-04: Verify core gateway/tunnel status, check RADIUS/DNS health, inspect switch port.",
    ),
    CategoryRule(
        category="identity_access",
        target_group="L3-Cloud-Identity",
        base_urgency=1.6,
        keywords={
            "sso": 3.4,
            "okta": 3.5,
            "entra": 3.5,
            "azure ad": 3.4,
            "mfa": 3.3,
            "2fa": 3.1,
            "saml": 3.6,
            "oauth": 3.2,
            "rbac": 3.0,
            "role permission": 2.8,
            "locked out": 2.7,
            "token expired": 2.9,
            "ldap": 3.2,
            "active directory": 3.0,
            "iam": 3.1,
        },
        runbook_hint="Runbook IAM-02: Inspect IdP audit log, reset MFA factor if verified, validate SAML claim mapping.",
    ),
    CategoryRule(
        category="endpoint_hardware",
        target_group="L1-Service-Desk",
        base_urgency=1.0,
        keywords={
            "laptop": 2.8,
            "docking station": 3.2,
            "monitor": 2.9,
            "keyboard": 2.7,
            "battery": 2.9,
            "bsod": 3.4,
            "blue screen": 3.4,
            "webcam": 2.5,
            "headset": 2.5,
            "printer": 2.8,
            "ram": 2.4,
            "ssd": 2.6,
            "boot loop": 3.3,
            "hardware replacement": 3.2,
        },
        runbook_hint="Runbook EUC-03: Collect serial/asset tag, run hardware diagnostics, stage spare loaner if needed.",
    ),
    CategoryRule(
        category="saas_collaboration",
        target_group="L1-Service-Desk",
        base_urgency=0.9,
        keywords={
            "slack": 3.1,
            "zoom": 3.0,
            "teams": 2.8,
            "outlook": 3.1,
            "google workspace": 3.0,
            "shared mailbox": 3.2,
            "calendar": 2.6,
            "license": 2.8,
            "distribution list": 3.0,
            "jira": 2.9,
            "confluence": 2.9,
            "onboarding": 2.5,
            "email bounce": 2.8,
        },
        runbook_hint="Runbook SaaS-05: Verify license SKU assignment, group membership sync, and service status page.",
    ),
)

BLAST_RADIUS_SIGNALS: dict[str, float] = {
    "entire floor": 3.2,
    "entire office": 3.5,
    "all users": 3.8,
    "multiple users": 2.6,
    "company-wide": 3.8,
    "production down": 4.0,
    "complete outage": 3.8,
    "cannot work": 1.5,
    "blocking release": 2.4,
    "executive": 1.4,
    "cfo": 1.5,
    "ceo": 1.6,
    "vp ": 1.0,
    "urgent": 1.2,
    "immediately": 1.2,
    "data breach": 4.0,
    "active attack": 4.2,
    "critical": 2.2,
}

LOW_URGENCY_SIGNALS: dict[str, float] = {
    "whenever convenient": -2.2,
    "no rush": -2.4,
    "low priority": -2.0,
    "next week": -2.0,
    "nice to have": -1.8,
    "new hire next month": -2.0,
    "spare": -1.2,
    "cosmetic": -1.8,
}

TICKET_CODE_RE = re.compile(r"\b(?:ERR|HTTP|VPN|MFA|INC)[-_ ]?\d{2,5}\b", re.IGNORECASE)


@dataclass(frozen=True)
class TriageResult:
    """Output of automated Python ticket triage."""

    predicted_category: str
    predicted_group: str
    predicted_priority: str
    zammad_priority_name: str
    confidence: float
    tags: tuple[str, ...]
    matched_signals: tuple[str, ...]
    triage_note: str


class TriageEngine:
    """Deterministic NLP/rule-based IT support ticket triage classifier."""

    def triage(self, title: str, body: str) -> TriageResult:
        text = f"{title} {body}".lower()

        best_rule = CATEGORY_RULES[-1]
        best_score = -1.0
        second_score = 0.0
        matched_keywords: list[str] = []

        for rule in CATEGORY_RULES:
            score = 0.0
            rule_hits: list[str] = []
            for kw, weight in rule.keywords.items():
                if kw in text:
                    # Title matches carry stronger classification weight.
                    title_bonus = 1.25 if kw in title.lower() else 1.0
                    score += weight * title_bonus
                    rule_hits.append(kw)
            if score > best_score:
                second_score = max(best_score, 0.0)
                best_score = score
                best_rule = rule
                matched_keywords = rule_hits
            elif score > second_score:
                second_score = score

        if best_score <= 0.0:
            best_rule = CATEGORY_RULES[-1]
            confidence = 0.45
        else:
            margin = max(best_score - second_score, 0.0)
            confidence = min(0.99, round(0.55 + 0.08 * best_score + 0.05 * margin, 3))

        # Compute severity / priority score.
        urgency_score = best_rule.base_urgency
        urgency_hits: list[str] = []

        for signal, delta in BLAST_RADIUS_SIGNALS.items():
            if signal in text:
                urgency_score += delta
                urgency_hits.append(signal.strip())

        for signal, delta in LOW_URGENCY_SIGNALS.items():
            if signal in text:
                urgency_score += delta
                urgency_hits.append(signal.strip())

        if urgency_score >= 6.0:
            priority = "P1 - Critical"
        elif urgency_score >= 3.4:
            priority = "P2 - High"
        elif urgency_score >= 0.8:
            priority = "P3 - Normal"
        else:
            priority = "P4 - Low"

        policy = get_policy(priority)
        extracted_codes = TICKET_CODE_RE.findall(f"{title} {body}")
        tags = (
            "auto-triaged",
            f"cat:{best_rule.category}",
            f"prio:{priority.split()[0].lower()}",
        )

        signals = tuple(dict.fromkeys([*matched_keywords, *urgency_hits, *extracted_codes]))
        triage_note = (
            f"[Automated Triage]\n"
            f"- Category: {best_rule.category} (confidence: {confidence:.0%})\n"
            f"- Assigned Group: {best_rule.target_group}\n"
            f"- Priority: {priority} (SLA FRT: {policy.first_response_minutes}m, "
            f"Resolution: {policy.solution_minutes}m)\n"
            f"- Matched Signals: {', '.join(signals) if signals else 'general-fallback'}\n"
            f"- {best_rule.runbook_hint}"
        )

        return TriageResult(
            predicted_category=best_rule.category,
            predicted_group=best_rule.target_group,
            predicted_priority=priority,
            zammad_priority_name=policy.zammad_priority_name,
            confidence=confidence,
            tags=tags,
            matched_signals=signals,
            triage_note=triage_note,
        )
