CREATE TABLE IF NOT EXISTS dispatch_decisions (
    order_id TEXT PRIMARY KEY,
    feeder_id TEXT,
    status TEXT NOT NULL,
    reason TEXT NOT NULL,
    setpoint_mw TEXT,
    valid_from TEXT,
    operator_redacted TEXT,
    payload JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS dispatch_decisions_feeder_idx
    ON dispatch_decisions (feeder_id, valid_from);

CREATE INDEX IF NOT EXISTS dispatch_decisions_reason_idx
    ON dispatch_decisions (reason);

CREATE TABLE IF NOT EXISTS dispatch_runs (
    run_id BIGSERIAL PRIMARY KEY,
    summary JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS dispatch_runs_created_idx
    ON dispatch_runs (created_at);
