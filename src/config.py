"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    """Runtime settings for Zammad, metrics storage, and simulation."""

    zammad_url: str = os.getenv("ZAMMAD_URL", "http://localhost:8081").rstrip("/")
    zammad_admin_email: str = os.getenv("ZAMMAD_ADMIN_EMAIL", "admin@support-sim.local")
    zammad_admin_password: str = os.getenv("ZAMMAD_ADMIN_PASSWORD", "SupportSimAdmin!2026")
    zammad_api_token: str = os.getenv("ZAMMAD_API_TOKEN", "")

    metrics_db_host: str = os.getenv("METRICS_DB_HOST", "localhost")
    metrics_db_port: int = int(os.getenv("METRICS_DB_PORT", "5433"))
    metrics_db_name: str = os.getenv("METRICS_DB_NAME", "support_metrics")
    metrics_db_user: str = os.getenv("METRICS_DB_USER", "metrics")
    metrics_db_password: str = os.getenv("METRICS_DB_PASSWORD", "metrics_secret")
    sqlite_fallback_path: Path = Path(
        os.getenv("METRICS_DB_SQLITE_FALLBACK", "data/support_metrics.db")
    )

    simulation_ticket_count: int = int(os.getenv("SIMULATION_TICKET_COUNT", "240"))
    simulation_seed: int = int(os.getenv("SIMULATION_SEED", "42"))
    poll_interval_seconds: int = int(os.getenv("SIMULATION_POLL_INTERVAL_SECONDS", "5"))

    @property
    def postgres_dsn(self) -> str:
        """Return libpq connection string for the metrics PostgreSQL database."""
        return (
            f"host={self.metrics_db_host} "
            f"port={self.metrics_db_port} "
            f"dbname={self.metrics_db_name} "
            f"user={self.metrics_db_user} "
            f"password={self.metrics_db_password}"
        )


def get_settings() -> Settings:
    """Construct settings from current environment."""
    return Settings()
