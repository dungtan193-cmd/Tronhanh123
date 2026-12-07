CREATE TABLE IF NOT EXISTS support_conversations (
    id UUID PRIMARY KEY,
    token_hash TEXT UNIQUE,
    name VARCHAR(100) NOT NULL,
    phone VARCHAR(25) NOT NULL,
    email VARCHAR(254),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE support_conversations
    ADD COLUMN IF NOT EXISTS user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    ALTER COLUMN token_hash DROP NOT NULL;

CREATE UNIQUE INDEX IF NOT EXISTS support_conversations_user_idx
    ON support_conversations (user_id);

CREATE INDEX IF NOT EXISTS support_conversations_recent_idx
    ON support_conversations (updated_at DESC);

CREATE TABLE IF NOT EXISTS support_messages (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    conversation_id UUID NOT NULL REFERENCES support_conversations (id) ON DELETE CASCADE,
    sender VARCHAR(10) NOT NULL CHECK (sender IN ('visitor', 'support')),
    body VARCHAR(2000) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS support_messages_conversation_idx
    ON support_messages (conversation_id, id DESC);

CREATE TABLE IF NOT EXISTS support_chat_reads (
    conversation_id UUID NOT NULL REFERENCES support_conversations (id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    last_message_id BIGINT NOT NULL,
    PRIMARY KEY (conversation_id, user_id)
);
