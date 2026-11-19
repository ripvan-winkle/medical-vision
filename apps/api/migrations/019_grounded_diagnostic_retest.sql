-- One diagnostic retest per completed failed recovery. Original claims remain untouched.
CREATE TABLE IF NOT EXISTS vision_grounded_diagnostic_permits (
 id uuid PRIMARY KEY,
 source_completed_delivery_id uuid NOT NULL UNIQUE REFERENCES vision_grounded_recovery_deliveries(id),
 batch_id uuid NOT NULL UNIQUE,
 request_digest text NOT NULL,
 source_snapshot_digest text NOT NULL,
 authorization_record jsonb NOT NULL,
 status text NOT NULL CHECK(status IN ('prepared','authorized','consumed','revoked')),
 created_at timestamptz NOT NULL DEFAULT now(),
 consumed_at timestamptz
);
CREATE TABLE IF NOT EXISTS vision_grounded_diagnostic_deliveries
 (LIKE vision_grounded_followups INCLUDING ALL);
ALTER TABLE vision_grounded_diagnostic_deliveries ADD COLUMN IF NOT EXISTS permit_id uuid NOT NULL UNIQUE REFERENCES vision_grounded_diagnostic_permits(id);
ALTER TABLE vision_grounded_diagnostic_deliveries ADD COLUMN IF NOT EXISTS source_completed_delivery_id uuid NOT NULL UNIQUE REFERENCES vision_grounded_recovery_deliveries(id);
ALTER TABLE vision_grounded_diagnostic_deliveries ADD COLUMN IF NOT EXISTS diagnostic_batch_id uuid NOT NULL;
ALTER TABLE vision_grounded_diagnostic_deliveries ALTER COLUMN permit_id SET NOT NULL;
ALTER TABLE vision_grounded_diagnostic_deliveries ALTER COLUMN source_completed_delivery_id SET NOT NULL;
ALTER TABLE vision_grounded_diagnostic_deliveries ALTER COLUMN diagnostic_batch_id SET NOT NULL;
INSERT INTO vision_schema_version VALUES(19) ON CONFLICT DO NOTHING;

ALTER TABLE vision_grounded_private_diagnostics DROP CONSTRAINT IF EXISTS vision_grounded_private_diagnostics_attempt_kind_check;
ALTER TABLE vision_grounded_private_diagnostics ADD CONSTRAINT vision_grounded_private_diagnostics_attempt_kind_check CHECK(attempt_kind IN ('ordinary','recovery','diagnostic'));
