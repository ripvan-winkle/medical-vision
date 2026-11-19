ALTER TABLE vision_followup_turns
  ADD COLUMN IF NOT EXISTS requested_mode text NOT NULL DEFAULT 'local'
    CHECK (requested_mode IN ('local', 'qwen', 'knowledge'));
ALTER TABLE vision_followup_turns
  ADD COLUMN IF NOT EXISTS generation jsonb;
INSERT INTO vision_schema_version VALUES (24) ON CONFLICT DO NOTHING;
