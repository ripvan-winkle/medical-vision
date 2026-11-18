CREATE TABLE IF NOT EXISTS vision_summary_sources (
 id uuid PRIMARY KEY,
 owner_id uuid NOT NULL REFERENCES vision_users(id),
 run_id uuid NOT NULL REFERENCES vision_research_runs(id),
 fingerprint text NOT NULL,
 snapshot jsonb NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(owner_id,run_id,fingerprint)
);
INSERT INTO vision_schema_version VALUES (12) ON CONFLICT DO NOTHING;
