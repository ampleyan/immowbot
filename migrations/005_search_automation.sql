CREATE TABLE search_automation (
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    transaction_type TEXT NOT NULL CHECK (transaction_type IN ('sale', 'rent')),
    enabled BOOLEAN NOT NULL DEFAULT FALSE,
    interval_days INTEGER NOT NULL DEFAULT 1 CHECK (interval_days IN (1, 2)),
    run_at TEXT NOT NULL DEFAULT '08:00' CHECK (run_at ~ '^([01][0-9]|2[0-3]):[0-5][0-9]$'),
    last_run_at TIMESTAMPTZ,
    PRIMARY KEY (user_id, transaction_type)
);

CREATE TABLE user_notifications (
    user_id BIGINT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    telegram_chat_id TEXT
);
