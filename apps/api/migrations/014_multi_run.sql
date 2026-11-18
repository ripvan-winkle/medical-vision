ALTER TABLE vision_research_runs DROP CONSTRAINT IF EXISTS vision_research_runs_record_id_key;
ALTER TABLE vision_research_runs ADD COLUMN IF NOT EXISTS run_number integer NOT NULL DEFAULT 1 CHECK (run_number > 0);
CREATE UNIQUE INDEX IF NOT EXISTS vision_research_run_number ON vision_research_runs (record_id, run_number);
CREATE INDEX IF NOT EXISTS vision_research_current ON vision_research_runs (record_id, owner_id, run_number DESC);
CREATE TABLE IF NOT EXISTS vision_reanalysis_operations (
    owner_id uuid NOT NULL REFERENCES vision_users(id),
    request_id uuid NOT NULL,
    record_id uuid NOT NULL REFERENCES vision_image_records(id),
    previous_run_id uuid NOT NULL REFERENCES vision_research_runs(id),
    run_id uuid NOT NULL UNIQUE REFERENCES vision_research_runs(id),
    intent jsonb NOT NULL,
    PRIMARY KEY (owner_id, request_id)
);
INSERT INTO vision_schema_version VALUES (14) ON CONFLICT DO NOTHING;
