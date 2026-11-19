ALTER TABLE vision_e3_pilot_turns ADD COLUMN IF NOT EXISTS created_at timestamptz NOT NULL DEFAULT now();
CREATE INDEX IF NOT EXISTS vision_e3_pilot_revisit_idx
    ON vision_e3_pilot_turns (owner_id, run_id, base, body_key, created_at DESC, operation_id DESC);
INSERT INTO vision_schema_version VALUES (26) ON CONFLICT DO NOTHING;
