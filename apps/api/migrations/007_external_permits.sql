CREATE TABLE IF NOT EXISTS vision_external_permits (id uuid PRIMARY KEY, run_id uuid NOT NULL REFERENCES vision_research_runs(id), evidence_sha256 text NOT NULL CHECK (evidence_sha256 ~ '^[0-9a-f]{64}$'), attempt_id uuid UNIQUE REFERENCES vision_research_attempts(id), granted_at timestamptz NOT NULL DEFAULT now(), consumed_at timestamptz, CHECK ((attempt_id IS NULL) = (consumed_at IS NULL)));
CREATE UNIQUE INDEX IF NOT EXISTS vision_external_permits_pending ON vision_external_permits(run_id) WHERE attempt_id IS NULL;
INSERT INTO vision_schema_version VALUES (7) ON CONFLICT DO NOTHING;
