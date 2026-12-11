CREATE TABLE a2a_tasks (id text PRIMARY KEY, payload jsonb NOT NULL);
CREATE TABLE a2a_contexts (id text PRIMARY KEY, payload jsonb NOT NULL);
ALTER TABLE cards ADD COLUMN a2a_task_id text;
ALTER TABLE cards ADD COLUMN publish_attempted boolean NOT NULL DEFAULT false;
