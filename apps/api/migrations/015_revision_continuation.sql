ALTER TABLE vision_review_drafts ADD COLUMN IF NOT EXISTS continuation_source_id uuid;
ALTER TABLE vision_revisions ADD COLUMN IF NOT EXISTS continuation_source_id uuid;
ALTER TABLE vision_review_drafts DROP CONSTRAINT IF EXISTS vision_review_drafts_continuation_source_id_fkey;
ALTER TABLE vision_revisions DROP CONSTRAINT IF EXISTS vision_revisions_continuation_source_id_fkey;
ALTER TABLE vision_review_drafts DROP CONSTRAINT IF EXISTS vision_draft_continuation_same_run;
ALTER TABLE vision_review_drafts ADD CONSTRAINT vision_draft_continuation_same_run
    FOREIGN KEY(run_id, continuation_source_id) REFERENCES vision_revisions(run_id,id);
ALTER TABLE vision_revisions DROP CONSTRAINT IF EXISTS vision_revision_continuation_same_run;
ALTER TABLE vision_revisions ADD CONSTRAINT vision_revision_continuation_same_run
    FOREIGN KEY(run_id, continuation_source_id) REFERENCES vision_revisions(run_id,id);
CREATE TABLE IF NOT EXISTS vision_continuation_operations (
    run_id uuid NOT NULL REFERENCES vision_research_runs(id),
    owner_id uuid NOT NULL REFERENCES vision_users(id),
    operation_id uuid NOT NULL,
    fingerprint text NOT NULL,
    receipt jsonb NOT NULL,
    PRIMARY KEY (run_id, operation_id)
);
INSERT INTO vision_schema_version VALUES (15) ON CONFLICT DO NOTHING;
