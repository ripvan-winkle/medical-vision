-- Private evidence only. No ordinary product endpoint reads this table.
CREATE TABLE IF NOT EXISTS vision_grounded_private_diagnostics (
 attempt_id uuid NOT NULL,
 attempt_kind text NOT NULL CHECK(attempt_kind IN ('ordinary','recovery')),
 diagnostic jsonb NOT NULL,
 provider_http integer,
 captured_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(attempt_kind,attempt_id)
);
INSERT INTO vision_schema_version VALUES(18) ON CONFLICT DO NOTHING;
