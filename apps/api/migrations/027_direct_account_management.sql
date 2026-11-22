UPDATE vision_users SET disabled_at=now() WHERE password_hash IS NULL AND disabled_at IS NULL;
DROP TABLE IF EXISTS vision_invites;
INSERT INTO vision_schema_version VALUES (27) ON CONFLICT DO NOTHING;
