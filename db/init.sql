-- PostgreSQL schema for IT Support SLA Compliance & Triage Telemetry

CREATE TABLE IF NOT EXISTS simulation_runs (
    run_id              VARCHAR(64) PRIMARY KEY,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    seed                INTEGER NOT NULL,
    ticket_count        INTEGER NOT NULL,
    baseline_avg_res_min    DOUBLE PRECISION NOT NULL,
    automated_avg_res_min   DOUBLE PRECISION NOT NULL,
    resolution_reduction_pct DOUBLE PRECISION NOT NULL,
    baseline_avg_frt_min    DOUBLE PRECISION NOT NULL,
    automated_avg_frt_min   DOUBLE PRECISION NOT NULL,
    baseline_sla_pct        DOUBLE PRECISION NOT NULL,
    automated_sla_pct       DOUBLE PRECISION NOT NULL,
    triage_accuracy_pct     DOUBLE PRECISION NOT NULL,
    zammad_synced           BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS ticket_events (
    id                  BIGSERIAL PRIMARY KEY,
    run_id              VARCHAR(64) NOT NULL REFERENCES simulation_runs(run_id) ON DELETE CASCADE,
    mode                VARCHAR(16) NOT NULL CHECK (mode IN ('baseline', 'automated')),
    ticket_key          VARCHAR(32) NOT NULL,
    zammad_ticket_id    INTEGER,
    title               TEXT NOT NULL,
    category            VARCHAR(48) NOT NULL,
    true_priority       VARCHAR(24) NOT NULL,
    assigned_priority   VARCHAR(24) NOT NULL,
    required_group      VARCHAR(48) NOT NULL,
    assigned_group      VARCHAR(48) NOT NULL,
    assigned_agent      VARCHAR(64) NOT NULL,
    misrouted           BOOLEAN NOT NULL DEFAULT FALSE,
    triage_confidence   DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    created_at_sim      TIMESTAMPTZ NOT NULL,
    first_response_at   TIMESTAMPTZ NOT NULL,
    resolved_at         TIMESTAMPTZ NOT NULL,
    triage_latency_min  DOUBLE PRECISION NOT NULL,
    queue_wait_min      DOUBLE PRECISION NOT NULL,
    first_response_min  DOUBLE PRECISION NOT NULL,
    resolution_min      DOUBLE PRECISION NOT NULL,
    sla_frt_target_min  DOUBLE PRECISION NOT NULL,
    sla_res_target_min  DOUBLE PRECISION NOT NULL,
    sla_frt_met         BOOLEAN NOT NULL,
    sla_res_met         BOOLEAN NOT NULL,
    sla_compliant       BOOLEAN NOT NULL,
    tags                TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_ticket_events_run_mode
    ON ticket_events(run_id, mode);

CREATE INDEX IF NOT EXISTS idx_ticket_events_created_at
    ON ticket_events(created_at_sim);

CREATE INDEX IF NOT EXISTS idx_ticket_events_priority
    ON ticket_events(true_priority, mode);

CREATE OR REPLACE VIEW v_latest_run_summary AS
SELECT *
FROM simulation_runs
ORDER BY created_at DESC
LIMIT 1;
