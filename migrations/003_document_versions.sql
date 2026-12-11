CREATE TABLE document_versions (name text PRIMARY KEY, version integer NOT NULL);
INSERT INTO document_versions (name, version)
SELECT name, max(version) FROM documents GROUP BY name;
