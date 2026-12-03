"""Integration tests for workload generation, discrete-event simulation, and SQLite persistence."""

import sqlite3
from pathlib import Path

from src.config import Settings
from src.simulation import run_simulation


def test_end_to_end_simulation_reduces_resolution_and_persists(tmp_path: Path) -> None:
    db_file = tmp_path / "metrics.db"
    cfg = Settings(sqlite_fallback_path=db_file)

    report = run_simulation(
        ticket_count=120,
        seed=42,
        sync_zammad=False,
        force_sqlite=True,
        settings=cfg,
    )

    s = report.summary
    assert s.ticket_count == 120
    assert s.automated_avg_res_min < s.baseline_avg_res_min
    assert s.resolution_reduction_pct > 15.0
    assert s.automated_sla_pct > s.baseline_sla_pct
    assert s.triage_accuracy_pct >= 90.0
    assert len(report.events) == 240  # 120 baseline + 120 automated

    with sqlite3.connect(db_file) as conn:
        run_rows = conn.execute("SELECT COUNT(*) FROM simulation_runs").fetchone()[0]
        event_rows = conn.execute("SELECT COUNT(*) FROM ticket_events").fetchone()[0]

    assert run_rows == 1
    assert event_rows == 240
