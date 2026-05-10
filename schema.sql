-- ShopLister grassroots outreach queue.
-- Lives at scripts/data/queue.db (auto-created by reddit_monitor.py on first run).

CREATE TABLE IF NOT EXISTS seen (
    post_id  TEXT PRIMARY KEY,
    seen_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS drafts (
    post_id      TEXT PRIMARY KEY,
    sub          TEXT NOT NULL,
    author       TEXT NOT NULL,
    title        TEXT NOT NULL,
    url          TEXT NOT NULL,
    intent       INTEGER NOT NULL,
    reason       TEXT,
    reply        TEXT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'pending',
    created_at   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    reviewed_at  TEXT,
    CHECK (status IN ('pending', 'sent', 'rejected'))
);

CREATE TABLE IF NOT EXISTS sent (
    post_id     TEXT PRIMARY KEY,
    final_text  TEXT NOT NULL,
    sent_at     TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (post_id) REFERENCES drafts(post_id)
);

CREATE INDEX IF NOT EXISTS idx_drafts_status_intent
    ON drafts(status, intent DESC, created_at);
