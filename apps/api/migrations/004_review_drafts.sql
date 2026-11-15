CREATE SEQUENCE IF NOT EXISTS vision_review_revision_seq;
CREATE TABLE IF NOT EXISTS vision_review_drafts (run_id uuid PRIMARY KEY REFERENCES vision_research_runs(id), owner_id uuid NOT NULL REFERENCES vision_users(id), record_id uuid NOT NULL REFERENCES vision_image_records(id), base_token text NOT NULL, revision bigint NOT NULL CHECK (revision > 0), content jsonb NOT NULL, updated_at timestamptz NOT NULL DEFAULT now(), expires_at timestamptz NOT NULL);
CREATE INDEX IF NOT EXISTS vision_review_drafts_expiry_idx ON vision_review_drafts(expires_at);
CREATE TABLE IF NOT EXISTS vision_review_operations (run_id uuid NOT NULL REFERENCES vision_research_runs(id), owner_id uuid NOT NULL REFERENCES vision_users(id), operation_id uuid NOT NULL, fingerprint text NOT NULL, outcome text NOT NULL CHECK (outcome IN ('applied','unchanged','conflict')), revision bigint NOT NULL, created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (run_id,operation_id));
CREATE INDEX IF NOT EXISTS vision_review_operations_expiry_idx ON vision_review_operations(created_at);
INSERT INTO vision_schema_version VALUES (4) ON CONFLICT DO NOTHING;
