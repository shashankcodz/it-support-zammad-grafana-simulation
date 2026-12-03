# IT Support Desk Simulation (Zammad + Python Triage + Grafana SLA Dashboard)

An end-to-end IT support desk simulation that provisions **Zammad** via Docker Compose, runs an **automated Python ticket triage engine & live worker** over Zammad's REST API, benchmarks **Manual Intake vs. Automated Triage** via a discrete-event simulation, and visualizes SLA compliance in a pre-provisioned **Grafana** dashboard backed by **PostgreSQL**.

## Architecture

- **Zammad (`docker-compose.yml`)**: `zammad-postgresql`, `zammad-redis`, `zammad-memcached`, `zammad-init`, `zammad-railsserver`, `zammad-websocket`, `zammad-scheduler`, and `zammad-nginx` exposed on `http://localhost:8081`.
- **Automated Python Triage (`src/triage_engine.py`, `src/triage_worker.py`)**: Classifies incoming tickets across 5 IT categories (`security_incident`, `network_vpn`, `identity_access`, `endpoint_hardware`, `saas_collaboration`), assigns priority (`P1 - Critical` through `P4 - Low`) using blast-radius signals, routes to specialist queues (`L1-Service-Desk`, `L2-Network-Infra`, `L2-Endpoint-Security`, `L3-Cloud-Identity`), attaches tags, and writes an internal runbook note.
- **Discrete-Event A/B Simulation (`src/simulation.py`)**: Replays identical ticket workloads under **Baseline (Manual L1 FIFO Intake)** vs. **Automated Python Triage (Priority-Aware Specialist Routing)** and measures Mean Resolution Time (MTTR), First Response Time (FRT), Misrouting Rate, and SLA Compliance.
- **Grafana SLA Dashboard (`grafana/provisioning/`)**: Pre-provisioned PostgreSQL datasource (`metrics-db`) and **IT Support SLA Compliance & Automated Triage** dashboard exposed on `http://localhost:3000`.

## Quick Start

### 1. Python Setup & Local Simulation

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Run unit & integration tests
pytest -v

# Run standalone A/B benchmark (auto-falls back to SQLite if Docker metrics-db isn't running)
python scripts/run_simulation.py --tickets 240 --seed 42
```

### 2. Full Docker Stack (Zammad + PostgreSQL Telemetry + Grafana)

```powershell
Copy-Item .env.example .env
docker-compose up -d
```

Once `zammad-railsserver` is healthy on `http://localhost:8081`:
1. Complete the initial Zammad admin setup (or create the admin user matching `.env`) and optionally set `ZAMMAD_API_TOKEN` in `.env`.
2. Bootstrap groups, agents, customers, and SLA policies in Zammad:
   ```powershell
   python scripts/bootstrap_zammad.py
   ```
3. Run the simulation and sync real tickets + triage updates into Zammad and PostgreSQL:
   ```powershell
   python scripts/run_simulation.py --tickets 240 --seed 42 --sync-zammad --zammad-limit 30
   ```
4. Open Grafana at `http://localhost:3000` (`admin` / `admin`) to view the **IT Support SLA Compliance & Automated Triage** dashboard.
5. (Optional) Start the continuous triage polling worker for live Zammad tickets:
   ```powershell
   python scripts/run_triage_worker.py
   ```
