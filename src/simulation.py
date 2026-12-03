"""Discrete-event IT support simulation comparing manual vs. automated Python triage."""

from __future__ import annotations

import heapq
import random
import uuid
from dataclasses import dataclass
from datetime import timedelta
from statistics import mean

from src.bootstrap_zammad import AGENTS, bootstrap_zammad, build_client
from src.config import Settings, get_settings
from src.metrics_store import MetricsStore, SimulationRunRecord, TicketEventRecord
from src.sla_evaluator import evaluate_sla, get_policy
from src.ticket_generator import SimulatedTicket, generate_workload
from src.triage_engine import TriageEngine
from src.zammad_client import ZammadClient


@dataclass
class AgentState:
    """Tracks availability of a simulated support engineer."""

    email: str
    group: str
    free_at_min: float = 0.0


@dataclass(frozen=True)
class SimulationReport:
    """Complete benchmark output for a simulation run."""

    summary: SimulationRunRecord
    events: list[TicketEventRecord]
    backend: str


def _build_agent_pools() -> dict[str, list[AgentState]]:
    pools: dict[str, list[AgentState]] = {}
    for email, _, _, group in AGENTS:
        pools.setdefault(group, []).append(AgentState(email=email, group=group))
    return pools


def _claim_earliest_agent(
    pools: dict[str, list[AgentState]],
    group: str,
    ready_at_min: float,
    work_duration_min: float,
) -> tuple[AgentState, float, float]:
    """Assign ticket to the earliest-available agent in `group`."""
    candidates = pools[group]
    agent = min(candidates, key=lambda a: a.free_at_min)
    start_min = max(ready_at_min, agent.free_at_min)
    wait_min = round(start_min - ready_at_min, 3)
    finish_min = round(start_min + work_duration_min, 3)
    agent.free_at_min = finish_min
    return agent, wait_min, finish_min


def _simulate_baseline(
    run_id: str,
    tickets: list[SimulatedTicket],
    seed: int,
) -> list[TicketEventRecord]:
    """Simulate manual FIFO L1 intake triage without automated classification."""
    rng = random.Random(seed + 101)
    pools = _build_agent_pools()
    specialist_groups = ["L2-Network-Infra", "L2-Endpoint-Security", "L3-Cloud-Identity"]
    events: list[TicketEventRecord] = []

    for ticket in tickets:
        # 1. Manual L1 intake queue (FIFO, default P3 priority, no urgency sorting)
        triage_work = round(rng.uniform(4.5, 9.5), 2)
        l1_agent, intake_wait, intake_done = _claim_earliest_agent(
            pools,
            "L1-Service-Desk",
            ticket.arrival_offset_min,
            triage_work,
        )
        triage_latency = round((intake_done - ticket.arrival_offset_min), 2)

        # 2. Manual routing decision (human L1 misroutes ~24% of specialist tickets)
        misrouted = False
        if ticket.required_group == "L1-Service-Desk":
            assigned_group = "L1-Service-Desk"
        else:
            if rng.random() < 0.24:
                misrouted = True
                wrong_choices = [g for g in specialist_groups if g != ticket.required_group]
                assigned_group = rng.choice(wrong_choices)
            else:
                assigned_group = ticket.required_group

        bounce_penalty = 0.0
        ready_for_specialist = intake_done
        if misrouted:
            bounce_work = round(rng.uniform(10.0, 18.0), 2)
            _, bounce_wait, bounce_done = _claim_earliest_agent(
                pools,
                assigned_group,
                ready_for_specialist,
                bounce_work,
            )
            bounce_penalty = round(bounce_wait + bounce_work, 2)
            ready_for_specialist = bounce_done

        # 3. Actual resolution in required specialist group (no runbook enrichment: +12% time)
        resolve_work = round(ticket.base_work_minutes * 1.12, 2)
        resolver, spec_wait, finish_min = _claim_earliest_agent(
            pools,
            ticket.required_group,
            ready_for_specialist,
            resolve_work,
        )

        # First response happens when either L1 starts investigating (for L1 tickets)
        # or when the specialist opens the ticket in the target group.
        if ticket.required_group == "L1-Service-Desk":
            frt_min = round(intake_wait + triage_work, 2)
        else:
            frt_min = round(triage_latency + bounce_penalty + spec_wait + 2.0, 2)

        resolution_min = round(finish_min - ticket.arrival_offset_min, 2)
        total_wait_min = round(intake_wait + bounce_penalty + spec_wait, 2)

        sla = evaluate_sla(ticket.true_priority, frt_min, resolution_min)

        events.append(
            TicketEventRecord(
                run_id=run_id,
                mode="baseline",
                ticket_key=ticket.ticket_key,
                zammad_ticket_id=None,
                title=ticket.title,
                category=ticket.category,
                true_priority=ticket.true_priority,
                assigned_priority="P3 - Normal",
                required_group=ticket.required_group,
                assigned_group=assigned_group,
                assigned_agent=resolver.email if ticket.required_group != "L1-Service-Desk" else l1_agent.email,
                misrouted=misrouted,
                triage_confidence=0.0,
                created_at_sim=ticket.created_at_sim,
                first_response_at=ticket.created_at_sim + timedelta(minutes=frt_min),
                resolved_at=ticket.created_at_sim + timedelta(minutes=resolution_min),
                triage_latency_min=triage_latency,
                queue_wait_min=total_wait_min,
                first_response_min=frt_min,
                resolution_min=resolution_min,
                sla_frt_target_min=sla.frt_target_min,
                sla_res_target_min=sla.res_target_min,
                sla_frt_met=sla.frt_met,
                sla_res_met=sla.res_met,
                sla_compliant=sla.compliant,
                tags="manual-intake",
            )
        )

    return events


def _simulate_automated(
    run_id: str,
    tickets: list[SimulatedTicket],
    engine: TriageEngine,
    zammad_id_map: dict[str, int] | None = None,
) -> list[TicketEventRecord]:
    """Simulate automated Python triage + priority-aware specialist queue dispatch."""
    pools = _build_agent_pools()
    triage_decisions = {t.ticket_key: engine.triage(t.title, t.body) for t in tickets}

    # Priority queues per support group: heap entries are (ready_time_bucket, prio_rank, arrival, seq, payload)
    # Using a discrete-event loop so high-priority tickets waiting in queue preempt lower ones.
    pending_by_group: dict[str, list[tuple[int, float, int, SimulatedTicket, str, float]]] = {
        group: [] for group in pools
    }
    remaining = len(tickets)
    arrivals = list(enumerate(tickets))
    arrival_idx = 0
    results: dict[str, TicketEventRecord] = {}

    def _enqueue_next_batch() -> None:
        nonlocal arrival_idx
        if arrival_idx >= len(arrivals):
            return
        target_t = arrivals[arrival_idx][1].arrival_offset_min
        while arrival_idx < len(arrivals) and arrivals[arrival_idx][1].arrival_offset_min <= target_t:
            seq, ticket = arrivals[arrival_idx]
            decision = triage_decisions[ticket.ticket_key]
            rank = get_policy(decision.predicted_priority).priority_rank
            ready_at = ticket.arrival_offset_min + 0.1
            heapq.heappush(
                pending_by_group[decision.predicted_group],
                (rank, ready_at, seq, ticket, decision.predicted_group, 0.0),
            )
            arrival_idx += 1

    while len(results) < remaining:
        # Determine earliest dispatchable group event across all non-empty queues.
        best_group: str | None = None
        best_dispatch_t = float("inf")
        for group, heap in pending_by_group.items():
            if not heap:
                continue
            earliest_agent = min(pools[group], key=lambda a: a.free_at_min)
            earliest_ticket_t = min(item[1] for item in heap)
            candidate_t = max(earliest_agent.free_at_min, earliest_ticket_t)
            if candidate_t < best_dispatch_t:
                best_dispatch_t = candidate_t
                best_group = group

        next_arrival_t = (
            arrivals[arrival_idx][1].arrival_offset_min + 0.1
            if arrival_idx < len(arrivals)
            else float("inf")
        )

        # Advance to the next arrival before dispatching if it arrives at or before best_dispatch_t.
        if next_arrival_t <= best_dispatch_t:
            _enqueue_next_batch()
            continue

        assert best_group is not None
        heap = pending_by_group[best_group]
        agent = min(pools[best_group], key=lambda a: a.free_at_min)
        ready_items = [item for item in heap if item[1] <= best_dispatch_t]
        chosen = min(ready_items, key=lambda item: (item[0], item[1], item[2]))
        heap.remove(chosen)
        heapq.heapify(heap)

        rank, ready_at, seq, ticket, assigned_group, prior_penalty = chosen
        decision = triage_decisions[ticket.ticket_key]

        if assigned_group != ticket.required_group and prior_penalty == 0.0:
            # Honest classifier misroute: brief initial inspection then re-route to true group.
            inspect_work = 6.0
            start_min = max(ready_at, agent.free_at_min)
            wait_min = start_min - ready_at
            done_min = start_min + inspect_work
            agent.free_at_min = done_min
            heapq.heappush(
                pending_by_group[ticket.required_group],
                (rank, done_min, seq, ticket, ticket.required_group, wait_min + inspect_work),
            )
            continue

        # Specialist resolves with runbook hints (~8% faster diagnostics).
        resolve_work = round(ticket.base_work_minutes * 0.92, 2)
        start_min = max(ready_at, agent.free_at_min)
        wait_min = round((start_min - ready_at) + prior_penalty, 2)
        finish_min = round(start_min + resolve_work, 2)
        agent.free_at_min = finish_min

        triage_latency = 0.1
        frt_min = round(triage_latency + wait_min + 0.5, 2)
        resolution_min = round(finish_min - ticket.arrival_offset_min, 2)
        sla = evaluate_sla(ticket.true_priority, frt_min, resolution_min)

        misrouted = decision.predicted_group != ticket.required_group
        results[ticket.ticket_key] = TicketEventRecord(
            run_id=run_id,
            mode="automated",
            ticket_key=ticket.ticket_key,
            zammad_ticket_id=(zammad_id_map or {}).get(ticket.ticket_key),
            title=ticket.title,
            category=ticket.category,
            true_priority=ticket.true_priority,
            assigned_priority=decision.predicted_priority,
            required_group=ticket.required_group,
            assigned_group=decision.predicted_group,
            assigned_agent=agent.email,
            misrouted=misrouted,
            triage_confidence=decision.confidence,
            created_at_sim=ticket.created_at_sim,
            first_response_at=ticket.created_at_sim + timedelta(minutes=frt_min),
            resolved_at=ticket.created_at_sim + timedelta(minutes=resolution_min),
            triage_latency_min=triage_latency,
            queue_wait_min=wait_min,
            first_response_min=frt_min,
            resolution_min=resolution_min,
            sla_frt_target_min=sla.frt_target_min,
            sla_res_target_min=sla.res_target_min,
            sla_frt_met=sla.frt_met,
            sla_res_met=sla.res_met,
            sla_compliant=sla.compliant,
            tags=",".join(decision.tags),
        )

    return [results[t.ticket_key] for t in tickets]


def _sync_tickets_to_zammad(
    client: ZammadClient,
    tickets: list[SimulatedTicket],
    engine: TriageEngine,
    limit: int = 30,
) -> dict[str, int]:
    """Create and auto-triage a representative batch of tickets in a live Zammad server."""
    bootstrap_zammad(client)
    id_map: dict[str, int] = {}
    for ticket in tickets[:limit]:
        created = client.create_ticket(
            title=f"[{ticket.ticket_key}] {ticket.title}",
            body=ticket.body,
            group="Intake-Queue",
            customer=ticket.customer_email,
            priority="2 normal",
            state="new",
        )
        zammad_id = int(created["id"])
        id_map[ticket.ticket_key] = zammad_id

        decision = engine.triage(ticket.title, ticket.body)
        group_agents = [e for e, _, _, g in AGENTS if g == decision.predicted_group]
        client.update_ticket(
            zammad_id,
            group=decision.predicted_group,
            priority=decision.zammad_priority_name,
            state="closed",
            owner_email=group_agents[0] if group_agents else None,
            internal_note=decision.triage_note,
            tags=list(decision.tags),
        )
    return id_map


def run_simulation(
    *,
    ticket_count: int | None = None,
    seed: int | None = None,
    sync_zammad: bool = False,
    zammad_sync_limit: int = 30,
    force_sqlite: bool = False,
    settings: Settings | None = None,
) -> SimulationReport:
    """Execute the end-to-end A/B IT support simulation and persist telemetry."""
    cfg = settings or get_settings()
    count = ticket_count or cfg.simulation_ticket_count
    sim_seed = cfg.simulation_seed if seed is None else seed
    run_id = f"run-{sim_seed}-{uuid.uuid4().hex[:8]}"

    workload = generate_workload(count=count, seed=sim_seed)
    engine = TriageEngine()

    zammad_id_map: dict[str, int] = {}
    zammad_synced = False
    if sync_zammad:
        client = build_client(cfg)
        if not client.is_reachable():
            raise RuntimeError(
                f"Zammad is not reachable at {cfg.zammad_url}. Start Docker stack before --sync-zammad."
            )
        zammad_id_map = _sync_tickets_to_zammad(client, workload, engine, limit=zammad_sync_limit)
        zammad_synced = True

    baseline_events = _simulate_baseline(run_id, workload, sim_seed)
    automated_events = _simulate_automated(run_id, workload, engine, zammad_id_map)

    base_avg_res = round(mean(e.resolution_min for e in baseline_events), 2)
    auto_avg_res = round(mean(e.resolution_min for e in automated_events), 2)
    reduction_pct = round(((base_avg_res - auto_avg_res) / base_avg_res) * 100.0, 2)

    base_avg_frt = round(mean(e.first_response_min for e in baseline_events), 2)
    auto_avg_frt = round(mean(e.first_response_min for e in automated_events), 2)

    base_sla_pct = round(
        (sum(1 for e in baseline_events if e.sla_compliant) / len(baseline_events)) * 100.0,
        2,
    )
    auto_sla_pct = round(
        (sum(1 for e in automated_events if e.sla_compliant) / len(automated_events)) * 100.0,
        2,
    )
    triage_accuracy_pct = round(
        (sum(1 for e in automated_events if not e.misrouted) / len(automated_events)) * 100.0,
        2,
    )

    summary = SimulationRunRecord(
        run_id=run_id,
        seed=sim_seed,
        ticket_count=count,
        baseline_avg_res_min=base_avg_res,
        automated_avg_res_min=auto_avg_res,
        resolution_reduction_pct=reduction_pct,
        baseline_avg_frt_min=base_avg_frt,
        automated_avg_frt_min=auto_avg_frt,
        baseline_sla_pct=base_sla_pct,
        automated_sla_pct=auto_sla_pct,
        triage_accuracy_pct=triage_accuracy_pct,
        zammad_synced=zammad_synced,
    )

    all_events = [*baseline_events, *automated_events]
    backend = MetricsStore(cfg, force_sqlite=force_sqlite).save_run(summary, all_events)
    return SimulationReport(summary=summary, events=all_events, backend=backend)
