"""CLI entrypoint to run the end-to-end IT support simulation and report metrics."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.simulation import run_simulation


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run IT support A/B simulation (manual baseline vs. automated Python triage)."
    )
    parser.add_argument("--tickets", type=int, default=240, help="Number of tickets to simulate.")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for reproducibility.")
    parser.add_argument(
        "--sync-zammad",
        action="store_true",
        help="Create and auto-triage sample tickets against a live Zammad server.",
    )
    parser.add_argument(
        "--zammad-limit",
        type=int,
        default=30,
        help="Number of tickets to replay into Zammad when --sync-zammad is enabled.",
    )
    parser.add_argument(
        "--sqlite",
        action="store_true",
        help="Write telemetry directly to local SQLite fallback instead of trying PostgreSQL.",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

    report = run_simulation(
        ticket_count=args.tickets,
        seed=args.seed,
        sync_zammad=args.sync_zammad,
        zammad_sync_limit=args.zammad_limit,
        force_sqlite=args.sqlite,
    )
    s = report.summary

    print("\n=== IT Support Simulation Benchmark ===")
    print(f"Run ID                   : {s.run_id}")
    print(f"Tickets Simulated        : {s.ticket_count} (seed={s.seed})")
    print(f"Telemetry Backend        : {report.backend}")
    print(f"Zammad Live Sync         : {'yes' if s.zammad_synced else 'no (simulation-only)'}")
    print("-" * 48)
    print(f"Baseline Avg Resolution  : {s.baseline_avg_res_min:.2f} min")
    print(f"Automated Avg Resolution : {s.automated_avg_res_min:.2f} min")
    print(f"Resolution Reduction     : {s.resolution_reduction_pct:.2f}%")
    print(f"Baseline Avg FRT         : {s.baseline_avg_frt_min:.2f} min")
    print(f"Automated Avg FRT        : {s.automated_avg_frt_min:.2f} min")
    print(f"Baseline SLA Compliance  : {s.baseline_sla_pct:.2f}%")
    print(f"Automated SLA Compliance : {s.automated_sla_pct:.2f}%")
    print(f"Triage Routing Accuracy  : {s.triage_accuracy_pct:.2f}%")


if __name__ == "__main__":
    main()
