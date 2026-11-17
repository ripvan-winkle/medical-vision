CREATE TABLE IF NOT EXISTS vision_v10_trial_bindings (
  case_id text PRIMARY KEY CHECK (case_id IN ('V10-A01','V10-A04','V10-A07','V10-A10','V10-A13')),
  run_id uuid NOT NULL UNIQUE REFERENCES vision_research_runs(id),
  owner_id uuid NOT NULL REFERENCES vision_users(id)
);
CREATE TABLE IF NOT EXISTS vision_v10_explanation_trials (
  case_id text PRIMARY KEY CHECK (case_id IN ('V10-A01','V10-A04','V10-A07','V10-A10','V10-A13')),
  run_id uuid NOT NULL REFERENCES vision_research_runs(id),
  owner_id uuid NOT NULL REFERENCES vision_users(id),
  focus text NOT NULL CHECK (focus IN ('E1','E2','E3','E4','E5')),
  knowledge_id text NOT NULL CHECK (knowledge_id IN ('K1','K2','K3','K4','K5')),
  corpus_sha256 text NOT NULL,
  source_snapshot jsonb NOT NULL,
  result_origin text NOT NULL CHECK (result_origin IN ('real_first_import','synthetic_mock','trial_provider')),
  status text NOT NULL CHECK (status IN ('inflight','pending_review','invalid_response','provider_error','unknown')),
  output_text text,
  provider_http_status integer CHECK (provider_http_status BETWEEN 100 AND 599),
  response_sha256 text,
  created_at timestamptz NOT NULL DEFAULT now(),
  finished_at timestamptz,
  CHECK ((status = 'pending_review') = (output_text IS NOT NULL)),
  UNIQUE (run_id, focus)
);
INSERT INTO vision_schema_version VALUES (9) ON CONFLICT DO NOTHING;
