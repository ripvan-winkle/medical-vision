CREATE TABLE IF NOT EXISTS vision_followup_turns (
  id uuid PRIMARY KEY,
  owner_id uuid NOT NULL REFERENCES vision_users(id),
  run_id uuid NOT NULL REFERENCES vision_research_runs(id),
  body_key text NOT NULL,
  operation_id uuid NOT NULL,
  question text NOT NULL CHECK (length(question) BETWEEN 1 AND 500),
  fingerprint text NOT NULL,
  status text NOT NULL CHECK (status IN ('pending','succeeded','failed')),
  answer jsonb,
  focus text,
  error_code text,
  retry_of uuid REFERENCES vision_followup_turns(id),
  superseded_by uuid REFERENCES vision_followup_turns(id),
  deleted boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT now(),
  finished_at timestamptz,
  UNIQUE (owner_id, run_id, operation_id),
  CHECK ((status = 'succeeded') = (answer IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS vision_followup_scope_idx ON vision_followup_turns (owner_id,run_id,body_key,created_at,id);
INSERT INTO vision_schema_version VALUES (11) ON CONFLICT DO NOTHING;
