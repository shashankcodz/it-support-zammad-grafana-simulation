"""Idempotent bootstrapper for Zammad groups, agents, customers, priorities, and SLAs."""

from __future__ import annotations

from dataclasses import dataclass

from src.config import Settings, get_settings
from src.sla_evaluator import SLA_POLICIES
from src.zammad_client import ZammadClient

SUPPORT_GROUPS: dict[str, str] = {
    "Intake-Queue": "Untriaged incoming IT support tickets awaiting classification",
    "L1-Service-Desk": "General service desk, endpoint hardware, and SaaS collaboration",
    "L2-Network-Infra": "Corporate VPN, Wi-Fi, switching, DNS, and firewall engineering",
    "L2-Endpoint-Security": "Phishing, EDR alerts, malware, and BitLocker security response",
    "L3-Cloud-Identity": "SSO/SAML, Entra ID, Okta, MFA, and RBAC directory engineering",
}

AGENTS: tuple[tuple[str, str, str, str], ...] = (
    ("maya.lin@support-sim.local", "Maya", "Lin", "L1-Service-Desk"),
    ("liam.patel@support-sim.local", "Liam", "Patel", "L1-Service-Desk"),
    ("noah.brooks@support-sim.local", "Noah", "Brooks", "L2-Network-Infra"),
    ("elena.vance@support-sim.local", "Elena", "Vance", "L2-Network-Infra"),
    ("omar.farooq@support-sim.local", "Omar", "Farooq", "L2-Endpoint-Security"),
    ("claire.cho@support-sim.local", "Claire", "Cho", "L2-Endpoint-Security"),
    ("lucas.meyer@support-sim.local", "Lucas", "Meyer", "L3-Cloud-Identity"),
    ("hannah.kim@support-sim.local", "Hannah", "Kim", "L3-Cloud-Identity"),
)

CUSTOMERS: tuple[tuple[str, str, str], ...] = (
    ("alex.morgan@corp.local", "Alex", "Morgan"),
    ("priya.nair@corp.local", "Priya", "Nair"),
    ("david.chen@corp.local", "David", "Chen"),
    ("sofia.rossi@corp.local", "Sofia", "Rossi"),
    ("marcus.reed@corp.local", "Marcus", "Reed"),
)


@dataclass(frozen=True)
class BootstrapSummary:
    """Summary of provisioned Zammad entities."""

    groups_ready: int
    agents_ready: int
    customers_ready: int
    slas_ready: int


def build_client(settings: Settings | None = None) -> ZammadClient:
    """Instantiate a ZammadClient from Settings."""
    cfg = settings or get_settings()
    return ZammadClient(
        base_url=cfg.zammad_url,
        api_token=cfg.zammad_api_token,
        username=cfg.zammad_admin_email,
        password=cfg.zammad_admin_password,
    )


def bootstrap_zammad(client: ZammadClient) -> BootstrapSummary:
    """Provision groups, agents, customers, priorities, and SLAs in Zammad."""
    for group_name, note in SUPPORT_GROUPS.items():
        client.ensure_group(group_name, note=note)

    client.grant_current_user_groups(list(SUPPORT_GROUPS.keys()))

    for email, first, last, group_name in AGENTS:
        client.ensure_user(
            email=email,
            firstname=first,
            lastname=last,
            roles=["Agent"],
            group_names=[group_name, "Intake-Queue"],
        )

    for email, first, last in CUSTOMERS:
        client.ensure_user(
            email=email,
            firstname=first,
            lastname=last,
            roles=["Customer"],
        )

    priority_by_name: dict[str, int] = {}
    for policy in SLA_POLICIES.values():
        prio = client.ensure_priority(policy.zammad_priority_name)
        priority_by_name[policy.zammad_priority_name] = int(prio["id"])

    slas_ready = 0
    for policy in SLA_POLICIES.values():
        prio_id = priority_by_name[policy.zammad_priority_name]
        client.ensure_sla(
            name=policy.name,
            priority_id=prio_id,
            first_response_time=policy.first_response_minutes,
            update_time=policy.update_minutes,
            solution_time=policy.solution_minutes,
        )
        slas_ready += 1

    return BootstrapSummary(
        groups_ready=len(SUPPORT_GROUPS),
        agents_ready=len(AGENTS),
        customers_ready=len(CUSTOMERS),
        slas_ready=slas_ready,
    )
