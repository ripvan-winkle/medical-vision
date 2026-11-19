ALTER TABLE vision_followup_turns
    ADD COLUMN IF NOT EXISTS quotes jsonb NOT NULL DEFAULT '[]'::jsonb
    CHECK (jsonb_typeof(quotes) = 'array');
INSERT INTO vision_schema_version VALUES (23) ON CONFLICT DO NOTHING;
