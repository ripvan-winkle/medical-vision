CREATE TABLE IF NOT EXISTS vision_knowledge_conversations (
  id uuid PRIMARY KEY,
  owner_id uuid NOT NULL REFERENCES vision_users(id),
  run_id uuid REFERENCES vision_research_runs(id),
  body_key text,
  scope_key text NOT NULL,
  knowledge_id text NOT NULL,
  entry_version text NOT NULL,
  entry jsonb NOT NULL,
  updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  CHECK ((run_id IS NULL) = (body_key IS NULL)),
  UNIQUE (owner_id, scope_key, knowledge_id, entry_version)
);
CREATE INDEX IF NOT EXISTS vision_knowledge_conversations_history
  ON vision_knowledge_conversations(owner_id, updated_at DESC, id);

CREATE TABLE IF NOT EXISTS vision_knowledge_turns (
  id uuid PRIMARY KEY,
  conversation_id uuid NOT NULL REFERENCES vision_knowledge_conversations(id),
  operation_id uuid NOT NULL,
  question text NOT NULL,
  status text NOT NULL CHECK (status IN ('pending','succeeded','no_match','no_basis','failed')),
  attempt integer NOT NULL DEFAULT 1 CHECK (attempt >= 1),
  answer text,
  created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  CHECK ((status = 'succeeded') = (answer IS NOT NULL)),
  UNIQUE (conversation_id, operation_id)
);
CREATE INDEX IF NOT EXISTS vision_knowledge_turns_order
  ON vision_knowledge_turns(conversation_id, created_at, id);
INSERT INTO vision_schema_version VALUES (22) ON CONFLICT DO NOTHING;
