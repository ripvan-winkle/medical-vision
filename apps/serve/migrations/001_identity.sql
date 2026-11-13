CREATE TABLE IF NOT EXISTS vision_schema_version (version integer PRIMARY KEY);
CREATE TABLE IF NOT EXISTS vision_users (id uuid PRIMARY KEY, username text NOT NULL UNIQUE, role text NOT NULL CHECK (role IN ('admin','user')), password_hash text, created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS vision_sessions (token_hash text PRIMARY KEY, user_id uuid NOT NULL REFERENCES vision_users(id), expires_at timestamptz NOT NULL);
CREATE TABLE IF NOT EXISTS vision_invites (user_id uuid PRIMARY KEY REFERENCES vision_users(id), token_hash text NOT NULL UNIQUE, expires_at timestamptz NOT NULL);
CREATE TABLE IF NOT EXISTS vision_login_attempts (identity_hash text PRIMARY KEY, failures integer NOT NULL, locked_until timestamptz, updated_at timestamptz NOT NULL);
INSERT INTO vision_schema_version VALUES (1) ON CONFLICT DO NOTHING;
