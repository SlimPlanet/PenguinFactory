CREATE TABLE development_runs (
    id uuid PRIMARY KEY,
    item_id text NOT NULL REFERENCES cards(item_id) ON DELETE CASCADE,
    reviewed_hash text NOT NULL,
    job_id text,
    status text NOT NULL CHECK (status IN
        ('queued','submitted','running','verified','publishing','published','stopped','failed')),
    created_at timestamptz NOT NULL DEFAULT now(),
    started_at timestamptz,
    finished_at timestamptz,
    diagnostic text,
    sources jsonb
);
CREATE UNIQUE INDEX one_active_development ON development_runs(item_id) WHERE finished_at IS NULL;
CREATE INDEX development_history ON development_runs(item_id, created_at DESC);

-- Never redeliver pre-migration work to the retired HTTP handler.
UPDATE outbox SET sent_at = now(), last_error = 'Legacy developer retired'
WHERE worker = 'developer' AND sent_at IS NULL;
UPDATE cards SET state = 'Failed', detail = 'Interrupted by upgrade. Check the branch before retrying.'
WHERE state IN ('Queued', 'Coding') AND NOT publish_attempted AND head_sha IS NULL;
