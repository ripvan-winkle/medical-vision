-- v0.19: distinct trial attempts, immutable input/source snapshots and review gates.
CREATE TABLE IF NOT EXISTS vision_grounded_followups (
    id uuid PRIMARY KEY,
    owner_id uuid NOT NULL REFERENCES vision_users(id),
    run_id uuid NOT NULL REFERENCES vision_research_runs(id),
    body_key text NOT NULL,
    operation_id uuid NOT NULL,
    question text NOT NULL,
    contract_version text NOT NULL,
    request_digest text NOT NULL UNIQUE,
    source_snapshot jsonb NOT NULL,
    status text NOT NULL CHECK (status IN ('inflight','pending_review','approved','failed','unknown','rejected')),
    response jsonb,
    response_digest text,
    error_code text,
    provider_http integer,
    created_at timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz,
    reviewed_at timestamptz,
    review_note text,
    UNIQUE(owner_id, operation_id),
    UNIQUE(owner_id, run_id, body_key, request_digest)
);
INSERT INTO vision_schema_version VALUES (16) ON CONFLICT DO NOTHING;
