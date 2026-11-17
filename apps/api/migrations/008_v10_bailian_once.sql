CREATE TABLE IF NOT EXISTS vision_v10_bailian_attempts (
  trial_key text PRIMARY KEY,
  request_key text NOT NULL UNIQUE,
  run_id uuid NOT NULL REFERENCES vision_research_runs(id),
  owner_id uuid NOT NULL REFERENCES vision_users(id),
  evidence_sha256 text NOT NULL,
  catalog_sha256 text NOT NULL,
  model text NOT NULL,
  prompt_version text NOT NULL,
  status text NOT NULL CHECK (status IN ('inflight','pending_review','invalid_response','provider_error','unknown')),
  provider_http_status integer CHECK (provider_http_status BETWEEN 100 AND 599),
  response_sha256 text,
  error_code text,
  created_at timestamptz NOT NULL DEFAULT now(),
  finished_at timestamptz
);
INSERT INTO vision_schema_version VALUES (8) ON CONFLICT DO NOTHING;
