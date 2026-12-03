"""Realistic IT support ticket workload generator for simulation and Zammad seeding."""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from src.bootstrap_zammad import CUSTOMERS


@dataclass(frozen=True)
class TicketTemplate:
    """Blueprint for generating realistic IT support tickets."""

    category: str
    required_group: str
    true_priority: str
    title_template: str
    body_template: str
    work_min_range: tuple[float, float]
    weight: float


TEMPLATES: tuple[TicketTemplate, ...] = (
    # --- P1 - Critical ---
    TicketTemplate(
        category="network_vpn",
        required_group="L2-Network-Infra",
        true_priority="P1 - Critical",
        title_template="Complete outage: corporate VPN gateway unreachable for entire office ({code})",
        body_template=(
            "Cisco AnyConnect and WireGuard tunnels are failing with {code} across the entire office. "
            "Multiple users cannot reach internal build servers or DNS. Production down for remote teams."
        ),
        work_min_range=(35.0, 65.0),
        weight=0.05,
    ),
    TicketTemplate(
        category="security_incident",
        required_group="L2-Endpoint-Security",
        true_priority="P1 - Critical",
        title_template="Critical EDR alert: suspected ransomware / unauthorized login on finance host ({code})",
        body_template=(
            "Defender EDR alert triggered on executive workstation showing suspicious credential harvest "
            "and active attack indicators ({code}). Urgent containment needed immediately."
        ),
        work_min_range=(40.0, 75.0),
        weight=0.04,
    ),
    TicketTemplate(
        category="identity_access",
        required_group="L3-Cloud-Identity",
        true_priority="P1 - Critical",
        title_template="SSO SAML outage: all users locked out of Okta / Entra ID ({code})",
        body_template=(
            "Company-wide SSO login loop with SAML token expired error ({code}). "
            "All users are unable to authenticate into Jira, Slack, or cloud consoles."
        ),
        work_min_range=(30.0, 58.0),
        weight=0.04,
    ),
    # --- P2 - High ---
    TicketTemplate(
        category="security_incident",
        required_group="L2-Endpoint-Security",
        true_priority="P2 - High",
        title_template="Phishing campaign targeting CFO and finance team ({code})",
        body_template=(
            "Multiple users received a spoofed invoice email with credential harvest link ({code}). "
            "Need immediate IOC sweep and quarantine of compromised mailboxes."
        ),
        work_min_range=(28.0, 52.0),
        weight=0.08,
    ),
    TicketTemplate(
        category="network_vpn",
        required_group="L2-Network-Infra",
        true_priority="P2 - High",
        title_template="High packet loss and DHCP failures on 4th floor Wi-Fi VLAN ({code})",
        body_template=(
            "Engineering wing Wi-Fi has severe latency and DHCP lease timeouts ({code}). "
            "Blocking release standups for multiple users on VLAN 40."
        ),
        work_min_range=(25.0, 48.0),
        weight=0.10,
    ),
    TicketTemplate(
        category="identity_access",
        required_group="L3-Cloud-Identity",
        true_priority="P2 - High",
        title_template="VP locked out after MFA device reset ({code})",
        body_template=(
            "Executive VP cannot complete Okta MFA push after phone replacement ({code}). "
            "Urgent access needed before customer briefing."
        ),
        work_min_range=(18.0, 35.0),
        weight=0.09,
    ),
    TicketTemplate(
        category="endpoint_hardware",
        required_group="L1-Service-Desk",
        true_priority="P2 - High",
        title_template="Laptop BSOD boot loop blocking developer before release ({code})",
        body_template=(
            "Primary workstation hits blue screen boot loop ({code}) right after firmware patch. "
            "Cannot work and blocking release deployment today."
        ),
        work_min_range=(24.0, 46.0),
        weight=0.07,
    ),
    # --- P3 - Normal ---
    TicketTemplate(
        category="network_vpn",
        required_group="L2-Network-Infra",
        true_priority="P3 - Normal",
        title_template="Intermittent VPN split-tunnel DNS resolution issue ({code})",
        body_template=(
            "Internal hostnames fail DNS lookup while connected over WireGuard VPN ({code}). "
            "External internet works normally; subnet route appears stale."
        ),
        work_min_range=(18.0, 36.0),
        weight=0.11,
    ),
    TicketTemplate(
        category="identity_access",
        required_group="L3-Cloud-Identity",
        true_priority="P3 - Normal",
        title_template="Entra ID RBAC role permission missing for staging OAuth app ({code})",
        body_template=(
            "Developer needs RBAC group sync in Azure AD / Entra for OAuth staging client ({code}). "
            "Active Directory group was added yesterday but SAML claims have not updated."
        ),
        work_min_range=(16.0, 34.0),
        weight=0.10,
    ),
    TicketTemplate(
        category="endpoint_hardware",
        required_group="L1-Service-Desk",
        true_priority="P3 - Normal",
        title_template="Docking station dual monitor flicker and USB-C charging drop ({code})",
        body_template=(
            "Thunderbolt docking station drops external monitor display every 20 minutes ({code}). "
            "Laptop battery discharges unless plugged directly."
        ),
        work_min_range=(15.0, 30.0),
        weight=0.11,
    ),
    TicketTemplate(
        category="saas_collaboration",
        required_group="L1-Service-Desk",
        true_priority="P3 - Normal",
        title_template="Shared mailbox and Outlook calendar sync error ({code})",
        body_template=(
            "Support team shared mailbox throws Outlook sync error ({code}) and distribution list "
            "replies are bouncing for external partners."
        ),
        work_min_range=(14.0, 28.0),
        weight=0.11,
    ),
    # --- P4 - Low ---
    TicketTemplate(
        category="saas_collaboration",
        required_group="L1-Service-Desk",
        true_priority="P4 - Low",
        title_template="Slack & Jira license provisioning for new hire next month ({code})",
        body_template=(
            "Onboarding request for new hire next month: please assign Google Workspace, Slack, "
            "and Confluence licenses whenever convenient. No rush."
        ),
        work_min_range=(10.0, 22.0),
        weight=0.05,
    ),
    TicketTemplate(
        category="endpoint_hardware",
        required_group="L1-Service-Desk",
        true_priority="P4 - Low",
        title_template="Request spare keyboard and headset replacement ({code})",
        body_template=(
            "Looking for a spare ergonomic keyboard and USB headset for home desk setup ({code}). "
            "Low priority, whenever convenient next week."
        ),
        work_min_range=(10.0, 20.0),
        weight=0.05,
    ),
    # --- Ambiguous / Cross-Domain Tickets (realistic triage edge cases) ---
    TicketTemplate(
        category="identity_access",
        required_group="L3-Cloud-Identity",
        true_priority="P3 - Normal",
        title_template="Outlook web login blocked on corporate Wi-Fi ({code})",
        body_template=(
            "User sees conditional access error after connecting to corporate Wi-Fi and opening Outlook ({code}). "
            "Session token needs refresh in directory."
        ),
        work_min_range=(16.0, 30.0),
        weight=0.04,
    ),
    TicketTemplate(
        category="security_incident",
        required_group="L2-Endpoint-Security",
        true_priority="P2 - High",
        title_template="Laptop stuck on BitLocker recovery after firmware update ({code})",
        body_template=(
            "Workstation laptop prompts for BitLocker recovery key after overnight patch ({code}). "
            "Cannot work until security engineering verifies device attestation."
        ),
        work_min_range=(20.0, 38.0),
        weight=0.04,
    ),
)


@dataclass(frozen=True)
class SimulatedTicket:
    """Single generated IT support ticket in the simulation workload."""

    ticket_key: str
    title: str
    body: str
    customer_email: str
    category: str
    true_priority: str
    required_group: str
    arrival_offset_min: float
    created_at_sim: datetime
    base_work_minutes: float


def generate_workload(
    count: int = 240,
    seed: int = 42,
    start_time: datetime | None = None,
) -> list[SimulatedTicket]:
    """Generate a deterministic, realistic multi-day stream of IT support tickets."""
    rng = random.Random(seed)
    base_start = start_time or datetime(2026, 11, 23, 8, 0, tzinfo=timezone.utc)
    weights = [t.weight for t in TEMPLATES]
    customer_emails = [c[0] for c in CUSTOMERS]

    # Distribute tickets across 5 simulated 9-hour business days (2700 min total)
    # with higher arrival density during morning login spikes and occasional bursts.
    arrival_offsets: list[float] = []
    for _ in range(count):
        day = rng.randint(0, 4)
        if rng.random() < 0.45:
            # Morning login & VPN rush (08:00 - 10:30)
            minute_in_day = rng.triangular(0.0, 150.0, 55.0)
        else:
            # Normal workday spread (10:30 - 17:00)
            minute_in_day = rng.uniform(150.0, 540.0)
        arrival_offsets.append(round(day * 540.0 + minute_in_day, 2))

    arrival_offsets.sort()

    tickets: list[SimulatedTicket] = []
    for idx, offset in enumerate(arrival_offsets, start=1):
        tmpl = rng.choices(TEMPLATES, weights=weights, k=1)[0]
        code_prefix = {
            "network_vpn": "VPN",
            "security_incident": "INC",
            "identity_access": "MFA",
            "endpoint_hardware": "ERR",
            "saas_collaboration": "HTTP",
        }[tmpl.category]
        code = f"{code_prefix}-{rng.randint(100, 999)}"
        work_min = round(rng.uniform(*tmpl.work_min_range), 2)

        # Map simulated workday offset onto real calendar days starting at base_start.
        day_idx = int(offset // 540.0)
        min_in_day = offset % 540.0
        created_at = base_start + timedelta(days=day_idx, minutes=min_in_day)

        tickets.append(
            SimulatedTicket(
                ticket_key=f"SIM-{idx:04d}",
                title=tmpl.title_template.format(code=code),
                body=tmpl.body_template.format(code=code),
                customer_email=rng.choice(customer_emails),
                category=tmpl.category,
                true_priority=tmpl.true_priority,
                required_group=tmpl.required_group,
                arrival_offset_min=offset,
                created_at_sim=created_at,
                base_work_minutes=work_min,
            )
        )

    return tickets
