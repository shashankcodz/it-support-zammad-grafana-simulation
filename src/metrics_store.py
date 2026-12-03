"""Dual-backend (PostgreSQL + SQLite fallback) telemetry store for Grafana & benchmarks."""

from __future__ import annotations

import logging
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from src.config import Settings, get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SimulationRunRecord:
    """Aggregate summary row for one A/B simulation run."""

    run_id: str
    seed: int
    ticket_count: int
    baseline_avg_res_min: float
    automated_avg_res_min: float
    resolution_reduction_pct: float
    baseline_avg_frt_min: float
    automated_avg_frt_min: float
    baseline_sla_pct: float
    automated_sla_pct: float
    triage_accuracy_pct: float
    zammad_synced: bool


@dataclass(frozen=True)
class TicketEventRecord:
    """Per-ticket lifecycle telemetry row."""

    run_id: str
    mode: str
    ticket_key: str
    zammad_ticket_id: int | None
    title: str
    category: str
    true_priority: str
    assigned_priority: str
    required_group: str
    assigned_group: str
    assigned_agent: str
    misrouted: bool
    triage_confidence: float
    created_at_sim: datetime
    first_response_at: datetime
    resolved_at: datetime
    triage_latency_min: float
    queue_wait_min: float
    first_response_min: float
    resolution_min: float
    sla_frt_target_min: float
    sla_res_target_min: float
    sla_frt_met: bool
    sla_res_met: bool
    sla_compliant: bool
    tags: str


SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS simulation_runs (
    run_id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    seed INTEGER NOT NULL,
    ticket_count INTEGER NOT NULL,
    baseline_avg_res_min REAL NOT NULL,
    automated_avg_res_min REAL NOT NULL,
    resolution_reduction_pct REAL NOT NULL,
    baseline_avg_frt_min REAL NOT NULL,
    automated_avg_frt_min REAL NOT NULL,
    baseline_sla_pct REAL NOT NULL,
    automated_sla_pct REAL NOT NULL,
    triage_accuracy_pct REAL NOT NULL,
    zammad_synced INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS ticket_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    mode TEXT NOT NULL,
    ticket_key TEXT NOT NULL,
    zammad_ticket_id INTEGER,
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    true_priority TEXT NOT NULL,
    assigned_priority TEXT NOT NULL,
    required_group TEXT NOT NULL,
    assigned_group TEXT NOT NULL,
    assigned_agent TEXT NOT NULL,
    misrouted INTEGER NOT NULL DEFAULT 0,
    triage_confidence REAL NOT NULL DEFAULT 0.0,
    created_at_sim TEXT NOT NULL,
    first_response_at TEXT NOT NULL,
    resolved_at TEXT NOT NULL,
    triage_latency_min REAL NOT NULL,
    queue_wait_min REAL NOT NULL,
    first_response_min REAL NOT NULL,
    resolution_min REAL NOT NULL,
    sla_frt_target_min REAL NOT NULL,
    sla_res_target_min REAL NOT NULL,
    sla_frt_met INTEGER NOT NULL,
    sla_res_met INTEGER NOT NULL,
    sla_compliant INTEGER NOT NULL,
    tags TEXT NOT NULL DEFAULT ''
);
"""


class MetricsStore:
    """Persists simulation telemetry to PostgreSQL (preferred) or SQLite fallback."""

    def __init__(self, settings: Settings | None = None, force_sqlite: bool = False) -> None:
        self.settings = settings or get_settings()
        self.force_sqlite = force_sqlite

    def save_run(
        self,
        summary: SimulationRunRecord,
        events: list[TicketEventRecord],
    ) -> str:
        """Persist run summary and ticket events; returns storage backend name."""
        if not self.force_sqlite:
            try:
                self._save_postgres(summary, events)
                return f"postgresql://{self.settings.metrics_db_host}:{self.settings.metrics_db_port}/{self.settings.metrics_db_name}"
            except Exception as exc:
                logger.warning(
                    "PostgreSQL metrics-db unavailable (%s); falling back to SQLite at %s",
                    exc,
                    self.settings.sqlite_fallback_path,
                )

        self._save_sqlite(summary, events, self.settings.sqlite_fallback_path)
        return f"sqlite:///{self.settings.sqlite_fallback_path}"

    def _save_postgres(
        self,
        summary: SimulationRunRecord,
        events: list[TicketEventRecord],
    ) -> None:
        import psycopg

        with psycopg.connect(self.settings.postgres_dsn, connect_timeout=3) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO simulation_runs (
                        run_id, seed, ticket_count,
                        baseline_avg_res_min, automated_avg_res_min, resolution_reduction_pct,
                        baseline_avg_frt_min, automated_avg_frt_min,
                        baseline_sla_pct, automated_sla_pct, triage_accuracy_pct, zammad_synced
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        summary.run_id,
                        summary.seed,
                        summary.ticket_count,
                        summary.baseline_avg_res_min,
                        summary.automated_avg_res_min,
                        summary.resolution_reduction_pct,
                        summary.baseline_avg_frt_min,
                        summary.automated_avg_frt_min,
                        summary.baseline_sla_pct,
                        summary.automated_sla_pct,
                        summary.triage_accuracy_pct,
                        summary.zammad_synced,
                    ),
                )
                cur.executemany(
                    """
                    INSERT INTO ticket_events (
                        run_id, mode, ticket_key, zammad_ticket_id, title, category,
                        true_priority, assigned_priority, required_group, assigned_group,
                        assigned_agent, misrouted, triage_confidence,
                        created_at_sim, first_response_at, resolved_at,
                        triage_latency_min, queue_wait_min, first_response_min, resolution_min,
                        sla_frt_target_min, sla_res_target_min, sla_frt_met, sla_res_met,
                        sla_compliant, tags
                    ) VALUES (
                        %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s,
                        %s, %s, %s,
                        %s, %s, %s,
                        %s, %s, %s, %s,
                        %s, %s, %s, %s,
                        %s, %s
                    )
                    """,
                    [
                        (
                            e.run_id,
                            e.mode,
                            e.ticket_key,
                            e.zammad_ticket_id,
                            e.title,
                            e.category,
                            e.true_priority,
                            e.assigned_priority,
                            e.required_group,
                            e.assigned_group,
                            e.assigned_agent,
                            e.misrouted,
                            e.triage_confidence,
                            e.created_at_sim,
                            e.first_response_at,
                            e.resolved_at,
                            e.triage_latency_min,
                            e.queue_wait_min,
                            e.first_response_min,
                            e.resolution_min,
                            e.sla_frt_target_min,
                            e.sla_res_target_min,
                            e.sla_frt_met,
                            e.sla_res_met,
                            e.sla_compliant,
                            e.tags,
                        )
                        for e in events
                    ],
                )
            conn.commit()

    def _save_sqlite(
        self,
        summary: SimulationRunRecord,
        events: list[TicketEventRecord],
        db_path: Path,
    ) -> None:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(db_path) as conn:
            conn.executescript(SQLITE_SCHEMA)
            conn.execute(
                """
                INSERT INTO simulation_runs (
                    run_id, seed, ticket_count,
                    baseline_avg_res_min, automated_avg_res_min, resolution_reduction_pct,
                    baseline_avg_frt_min, automated_avg_frt_min,
                    baseline_sla_pct, automated_sla_pct, triage_accuracy_pct, zammad_synced
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    summary.run_id,
                    summary.seed,
                    summary.ticket_count,
                    summary.baseline_avg_res_min,
                    summary.automated_avg_res_min,
                    summary.resolution_reduction_pct,
                    summary.baseline_avg_frt_min,
                    summary.automated_avg_frt_min,
                    summary.baseline_sla_pct,
                    summary.automated_sla_pct,
                    summary.triage_accuracy_pct,
                    int(summary.zammad_synced),
                ),
            )
            conn.executemany(
                """
                INSERT INTO ticket_events (
                    run_id, mode, ticket_key, zammad_ticket_id, title, category,
                    true_priority, assigned_priority, required_group, assigned_group,
                    assigned_agent, misrouted, triage_confidence,
                    created_at_sim, first_response_at, resolved_at,
                    triage_latency_min, queue_wait_min, first_response_min, resolution_min,
                    sla_frt_target_min, sla_res_target_min, sla_frt_met, sla_res_met,
                    sla_compliant, tags
                ) VALUES (
                    ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?,
                    ?, ?, ?,
                    ?, ?, ?,
                    ?, ?, ?, ?,
                    ?, ?, ?, ?,
                    ?, ?
                )
                """,
                [
                    (
                        e.run_id,
                        e.mode,
                        e.ticket_key,
                        e.zammad_ticket_id,
                        e.title,
                        e.category,
                        e.true_priority,
                        e.assigned_priority,
                        e.required_group,
                        e.assigned_group,
                        e.assigned_agent,
                        int(e.misrouted),
                        e.triage_confidence,
                        e.created_at_sim.isoformat(),
                        e.first_response_at.isoformat(),
                        e.resolved_at.isoformat(),
                        e.triage_latency_min,
                        e.queue_wait_min,
                        e.first_response_min,
                        e.resolution_min,
                        e.sla_frt_target_min,
                        e.sla_res_target_min,
                        int(e.sla_frt_met),
                        int(e.sla_res_met),
                        int(e.sla_compliant),
                        e.tags,
                    )
                    for e in events
                ],
            )
            conn.commit()
