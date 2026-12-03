"""CLI entrypoint to bootstrap Zammad groups, agents, customers, and SLA policies."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.bootstrap_zammad import bootstrap_zammad, build_client


def main() -> None:
    client = build_client()
    if not client.is_reachable():
        raise SystemExit(
            f"Zammad is not reachable at {client.base_url}. Ensure `docker-compose up -d` is healthy."
        )
    summary = bootstrap_zammad(client)
    print(
        f"Zammad bootstrapped: groups={summary.groups_ready}, "
        f"agents={summary.agents_ready}, customers={summary.customers_ready}, slas={summary.slas_ready}"
    )


if __name__ == "__main__":
    main()
