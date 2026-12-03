"""CLI entrypoint to run the live Zammad automated ticket triage worker."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.triage_worker import run_worker_loop


def main() -> None:
    parser = argparse.ArgumentParser(description="Poll Zammad and auto-triage incoming tickets.")
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run a single poll iteration and exit.",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    run_worker_loop(max_iterations=1 if args.once else None)


if __name__ == "__main__":
    main()
