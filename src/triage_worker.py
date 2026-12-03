"""Live polling worker that auto-triages incoming Zammad tickets."""

from __future__ import annotations

import logging
import time
from itertools import cycle

from src.bootstrap_zammad import AGENTS, build_client
from src.config import Settings, get_settings
from src.triage_engine import TriageEngine
from src.zammad_client import ZammadClient

logger = logging.getLogger(__name__)


def _group_agent_iterators() -> dict[str, cycle[str]]:
    by_group: dict[str, list[str]] = {}
    for email, _, _, group in AGENTS:
        by_group.setdefault(group, []).append(email)
    return {group: cycle(emails) for group, emails in by_group.items()}


def triage_pending_tickets(
    client: ZammadClient,
    engine: TriageEngine | None = None,
    *,
    group_agents: dict[str, cycle[str]] | None = None,
) -> int:
    """Inspect open/new untriaged Zammad tickets and apply automated triage."""
    triage_engine = engine or TriageEngine()
    agent_pool = group_agents or _group_agent_iterators()

    group_id_to_name = {int(g["id"]): g["name"] for g in client.list_groups()}
    candidates = client.search_tickets("state.name:new OR state.name:open")
    triaged_count = 0

    for ticket in candidates:
        ticket_id = int(ticket["id"])
        group_name = group_id_to_name.get(int(ticket.get("group_id", 0)), "")
        if group_name not in ("Intake-Queue", "Users", ""):
            continue

        articles = client.get_ticket_articles(ticket_id)
        if any("Automated Triage" in (a.get("subject") or "") for a in articles):
            continue

        body = "\n".join(str(a.get("body") or "") for a in articles)
        result = triage_engine.triage(str(ticket.get("title") or ""), body)
        owner = next(agent_pool[result.predicted_group]) if result.predicted_group in agent_pool else None

        client.update_ticket(
            ticket_id,
            group=result.predicted_group,
            priority=result.zammad_priority_name,
            state="open",
            owner_email=owner,
            internal_note=result.triage_note,
            tags=list(result.tags),
        )
        triaged_count += 1
        logger.info(
            "Triaged Zammad ticket #%s -> group=%s priority=%s owner=%s",
            ticket_id,
            result.predicted_group,
            result.predicted_priority,
            owner,
        )

    return triaged_count


def run_worker_loop(settings: Settings | None = None, max_iterations: int | None = None) -> None:
    """Continuously poll Zammad and triage newly arrived tickets."""
    cfg = settings or get_settings()
    client = build_client(cfg)
    engine = TriageEngine()
    agent_pool = _group_agent_iterators()

    iterations = 0
    while max_iterations is None or iterations < max_iterations:
        try:
            count = triage_pending_tickets(client, engine, group_agents=agent_pool)
            if count:
                logger.info("Processed %d tickets in poll cycle", count)
        except Exception as exc:
            logger.warning("Triage poll cycle failed: %s", exc)
        iterations += 1
        if max_iterations is not None and iterations >= max_iterations:
            break
        time.sleep(cfg.poll_interval_seconds)
