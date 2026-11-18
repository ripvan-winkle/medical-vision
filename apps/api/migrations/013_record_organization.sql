ALTER TABLE vision_image_records ADD COLUMN IF NOT EXISTS display_name text;
ALTER TABLE vision_image_records ADD COLUMN IF NOT EXISTS archived boolean NOT NULL DEFAULT false;
ALTER TABLE vision_image_records ADD COLUMN IF NOT EXISTS metadata_version bigint NOT NULL DEFAULT 0;
CREATE INDEX IF NOT EXISTS vision_records_organization_idx ON vision_image_records(owner_id, archived, created_at DESC, id DESC);
INSERT INTO vision_schema_version VALUES (13) ON CONFLICT DO NOTHING;
