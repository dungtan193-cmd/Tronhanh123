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
    ADD COLUMN IF NOT EXISTS channel VARCHAR(10) NOT NULL DEFAULT 'support' CHECK (channel IN ('support', 'ai')),
    ALTER COLUMN token_hash DROP NOT NULL;

CREATE UNIQUE INDEX IF NOT EXISTS support_conversations_user_channel_idx
    ON support_conversations (user_id, channel);

DROP INDEX IF EXISTS support_conversations_user_idx;

CREATE INDEX IF NOT EXISTS support_conversations_recent_idx
    ON support_conversations (updated_at DESC);

CREATE TABLE IF NOT EXISTS support_messages (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    conversation_id UUID NOT NULL REFERENCES support_conversations (id) ON DELETE CASCADE,
    sender VARCHAR(10) NOT NULL CONSTRAINT support_messages_sender_check CHECK (sender IN ('visitor', 'support', 'bot')),
    body VARCHAR(2000) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE support_messages ADD COLUMN IF NOT EXISTS links JSONB NOT NULL DEFAULT '[]'::jsonb;

DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'support_messages'::regclass
          AND conname = 'support_messages_sender_check'
          AND position('''bot''' in pg_get_constraintdef(oid)) = 0
    ) THEN
        ALTER TABLE support_messages
            DROP CONSTRAINT support_messages_sender_check,
            ADD CONSTRAINT support_messages_sender_check CHECK (sender IN ('visitor', 'support', 'bot'));
    END IF;
END;
$$;

CREATE INDEX IF NOT EXISTS support_messages_conversation_idx
    ON support_messages (conversation_id, id DESC);

CREATE TABLE IF NOT EXISTS support_chat_reads (
    conversation_id UUID NOT NULL REFERENCES support_conversations (id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    last_message_id BIGINT NOT NULL,
    PRIMARY KEY (conversation_id, user_id)
);

-- Câu hỏi trong luồng cũ đã được gửi cho quản trị viên. Chuyển riêng các phản hồi của bot.
WITH ai_threads AS (
    INSERT INTO support_conversations (id, user_id, name, phone, updated_at, channel)
    SELECT gen_random_uuid(), original.user_id, '', '', original.updated_at, 'ai'
    FROM support_conversations AS original
    WHERE original.channel = 'support' AND original.user_id IS NOT NULL
      AND EXISTS (
          SELECT 1 FROM support_messages AS message
          WHERE message.conversation_id = original.id AND message.sender = 'bot'
      )
    ON CONFLICT (user_id, channel) DO NOTHING
    RETURNING id, user_id
)
INSERT INTO support_chat_reads (conversation_id, user_id, last_message_id)
SELECT ai_threads.id, ai_threads.user_id, previous.last_message_id
FROM ai_threads
JOIN support_conversations AS original ON original.user_id = ai_threads.user_id AND original.channel = 'support'
JOIN support_chat_reads AS previous ON previous.conversation_id = original.id AND previous.user_id = original.user_id
ON CONFLICT DO NOTHING;

UPDATE support_messages AS message
SET conversation_id = ai.id
FROM support_conversations AS original
JOIN support_conversations AS ai ON ai.user_id = original.user_id AND ai.channel = 'ai'
WHERE message.conversation_id = original.id AND original.channel = 'support' AND message.sender = 'bot';
