ALTER TABLE vision_users ADD COLUMN IF NOT EXISTS disabled_at timestamptz;
CREATE INDEX IF NOT EXISTS vision_sessions_user_idx ON vision_sessions(user_id);
INSERT INTO vision_schema_version VALUES (21) ON CONFLICT DO NOTHING;
