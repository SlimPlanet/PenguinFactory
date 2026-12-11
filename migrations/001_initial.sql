CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE documents (
    id uuid PRIMARY KEY,
    name text NOT NULL,
    version integer NOT NULL,
    digest text NOT NULL,
    raw bytea,
    parse_error text,
    parsed boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (name, version),
    UNIQUE (name, digest)
);

CREATE TABLE embeddings (
    digest text PRIMARY KEY,
    content text NOT NULL,
    embedding vector(384),
    lexemes tsvector GENERATED ALWAYS AS (to_tsvector('simple', content)) STORED
);
CREATE INDEX embedding_keywords ON embeddings USING gin (lexemes);
CREATE INDEX embedding_distance ON embeddings USING hnsw (embedding vector_cosine_ops);

CREATE TABLE fragments (
    document_id uuid NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    position integer NOT NULL,
    digest text NOT NULL REFERENCES embeddings(digest),
    PRIMARY KEY (document_id, position)
);
CREATE INDEX fragments_digest ON fragments (digest);

CREATE TABLE outbox (
    key text PRIMARY KEY,
    worker text NOT NULL,
    route text NOT NULL,
    body jsonb NOT NULL,
    traceparent text,
    attempts integer NOT NULL DEFAULT 0,
    next_at timestamptz NOT NULL DEFAULT now(),
    lease_id uuid,
    sent_at timestamptz,
    last_error text
);
CREATE INDEX outbox_pending ON outbox (next_at) WHERE sent_at IS NULL;

CREATE TABLE conversations (
    thread_id text NOT NULL,
    run_id text NOT NULL,
    input jsonb NOT NULL,
    events jsonb NOT NULL DEFAULT '[]',
    finished_at timestamptz,
    PRIMARY KEY (thread_id, run_id)
);

CREATE TABLE cards (
    item_id text PRIMARY KEY,
    issue_number integer NOT NULL UNIQUE,
    state text NOT NULL,
    spec jsonb,
    reviewed_hash text,
    head_sha text,
    pull_number integer,
    detail text,
    changed_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE card_events (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    item_id text NOT NULL REFERENCES cards(item_id),
    state text NOT NULL,
    trace_id text,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE issue_requests (
    id uuid PRIMARY KEY,
    issue_number integer,
    attempted boolean NOT NULL DEFAULT false
);
