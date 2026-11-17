CREATE TABLE IF NOT EXISTS vision_v10_knowledge_attempts_v2 (
  case_id text PRIMARY KEY CHECK (case_id IN ('V10-A04','V10-A07','V10-A10','V10-A13')),
  run_id uuid NOT NULL REFERENCES vision_research_runs(id),
  owner_id uuid NOT NULL REFERENCES vision_users(id),
  contract_version text NOT NULL CHECK (contract_version = 'vision-v10-knowledge-only-v2'),
  focus text NOT NULL,
  knowledge_id text NOT NULL,
  scope_sha256 text NOT NULL,
  source_snapshot jsonb NOT NULL,
  status text NOT NULL CHECK (status IN ('inflight','pending_review','invalid_response','provider_error','unknown')),
  error_code text,
  knowledge_text text,
  response_sha256 text,
  provider_http_status integer CHECK (provider_http_status BETWEEN 100 AND 599),
  created_at timestamptz NOT NULL DEFAULT now(),
  finished_at timestamptz,
  CHECK ((status = 'pending_review') = (knowledge_text IS NOT NULL)),
  UNIQUE (run_id, focus, contract_version)
);
CREATE TABLE IF NOT EXISTS vision_v10_knowledge_approved_v2 (
  case_id text PRIMARY KEY CHECK (case_id IN ('V10-A01','V10-A04','V10-A07','V10-A10','V10-A13')),
  run_id uuid NOT NULL REFERENCES vision_research_runs(id),
  owner_id uuid NOT NULL REFERENCES vision_users(id),
  focus text NOT NULL,
  knowledge_id text NOT NULL,
  scope_sha256 text NOT NULL,
  source_snapshot jsonb NOT NULL,
  knowledge_text text NOT NULL,
  knowledge_sha256 text NOT NULL,
  result_origin text NOT NULL CHECK (result_origin IN ('real_first_import','trial_provider','synthetic_mock')),
  review_note text NOT NULL,
  reviewed_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (run_id, focus)
);
INSERT INTO vision_schema_version VALUES (10) ON CONFLICT DO NOTHING;
