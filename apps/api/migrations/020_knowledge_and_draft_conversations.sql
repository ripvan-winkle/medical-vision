CREATE TABLE IF NOT EXISTS vision_library_versions (
  knowledge_id text NOT NULL,
  version text NOT NULL,
  entry jsonb NOT NULL,
  registered_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY (knowledge_id,version)
);
CREATE TABLE IF NOT EXISTS vision_library_readings (
  owner_id uuid NOT NULL REFERENCES vision_users(id),
  knowledge_id text NOT NULL,
  version text NOT NULL,
  entry jsonb NOT NULL,
  read_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY(owner_id,knowledge_id,version)
);
CREATE INDEX IF NOT EXISTS vision_library_readings_order
  ON vision_library_readings(owner_id,read_at DESC,knowledge_id,version);
CREATE TABLE IF NOT EXISTS vision_followup_draft_bases (
  owner_id uuid NOT NULL REFERENCES vision_users(id),
  run_id uuid NOT NULL REFERENCES vision_research_runs(id),
  body_key text NOT NULL,
  revision bigint NOT NULL,
  snapshot jsonb NOT NULL,
  PRIMARY KEY(owner_id,run_id,body_key)
);
INSERT INTO vision_schema_version VALUES (20) ON CONFLICT DO NOTHING;
