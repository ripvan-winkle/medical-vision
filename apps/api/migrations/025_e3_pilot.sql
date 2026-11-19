CREATE TABLE IF NOT EXISTS vision_e3_pilot_turns (
    owner_id uuid NOT NULL REFERENCES vision_users(id),
    operation_id uuid NOT NULL,
    record_id uuid NOT NULL REFERENCES vision_image_records(id),
    run_id uuid NOT NULL REFERENCES vision_research_runs(id),
    base text NOT NULL,
    body_key text NOT NULL,
    topic text NOT NULL,
    actor text NOT NULL,
    parent_operation_id uuid,
    request jsonb NOT NULL,
    evidence jsonb NOT NULL,
    status text NOT NULL CHECK (status IN ('awaiting_receipt','completed','failed')),
    response jsonb,
    error_code text,
    PRIMARY KEY (owner_id, operation_id)
);
INSERT INTO vision_schema_version VALUES (25) ON CONFLICT DO NOTHING;
