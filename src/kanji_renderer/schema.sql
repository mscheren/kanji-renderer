-- name_source: 'default' (placeholder), 'inferred' (LLM), 'user' (renamed; never overwritten by inference)
CREATE TABLE IF NOT EXISTS analyses (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    name_source TEXT NOT NULL DEFAULT 'default' CHECK (name_source IN ('default', 'inferred', 'user')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Every image (render or chat attachment) belongs to one analysis and is deleted with it
CREATE TABLE IF NOT EXISTS images (
    id INTEGER PRIMARY KEY,
    analysis_id INTEGER NOT NULL REFERENCES analyses (id) ON DELETE CASCADE,
    sha256 TEXT NOT NULL,
    mime TEXT NOT NULL,
    data BLOB NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_images_analysis ON images (analysis_id);

-- analysis_id as primary key: exactly one render per analysis
CREATE TABLE IF NOT EXISTS renders (
    analysis_id INTEGER PRIMARY KEY REFERENCES analyses (id) ON DELETE CASCADE,
    image_id INTEGER NOT NULL REFERENCES images (id) ON DELETE CASCADE,
    result TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY,
    analysis_id INTEGER NOT NULL REFERENCES analyses (id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_messages_analysis ON messages (analysis_id, id);

CREATE TABLE IF NOT EXISTS message_images (
    message_id INTEGER NOT NULL REFERENCES messages (id) ON DELETE CASCADE,
    image_id INTEGER NOT NULL REFERENCES images (id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    PRIMARY KEY (message_id, position)
);

-- Analyses with the flag the sidebar needs
CREATE VIEW IF NOT EXISTS analysis_list AS
SELECT a.id, a.name, a.name_source, a.created_at, a.updated_at,
       EXISTS (SELECT 1 FROM renders r WHERE r.analysis_id = a.id) AS has_render
FROM analyses a;
