-- Explicit one-time recovery. Original global digest uniqueness is untouched.
CREATE TABLE IF NOT EXISTS vision_grounded_recovery_permits (
 id uuid PRIMARY KEY,
 supersedes_attempt_id uuid NOT NULL UNIQUE REFERENCES vision_grounded_followups(id),
 batch_id uuid NOT NULL UNIQUE,
 request_digest text NOT NULL,
 source_snapshot_digest text NOT NULL,
 authorization_record jsonb NOT NULL,
 status text NOT NULL CHECK(status IN ('prepared','authorized','consumed','revoked')),
 created_at timestamptz NOT NULL DEFAULT now(),
 consumed_at timestamptz
);
CREATE TABLE IF NOT EXISTS vision_grounded_recovery_deliveries
 (LIKE vision_grounded_followups INCLUDING ALL);
ALTER TABLE vision_grounded_recovery_deliveries ADD COLUMN IF NOT EXISTS permit_id uuid UNIQUE REFERENCES vision_grounded_recovery_permits(id);
ALTER TABLE vision_grounded_recovery_deliveries ADD COLUMN IF NOT EXISTS supersedes_attempt_id uuid UNIQUE REFERENCES vision_grounded_followups(id);
ALTER TABLE vision_grounded_recovery_deliveries ADD COLUMN IF NOT EXISTS recovery_batch_id uuid;
INSERT INTO vision_schema_version VALUES(17) ON CONFLICT DO NOTHING;
