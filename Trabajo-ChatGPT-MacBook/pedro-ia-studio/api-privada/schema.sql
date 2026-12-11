CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY, title TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS jobs(
 id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id), scene TEXT NOT NULL,
 kind TEXT NOT NULL CHECK(kind IN ('video','narracion','musica')), brief TEXT NOT NULL, idem TEXT NOT NULL UNIQUE,
 status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','processing','ready')),
 source TEXT, result_key TEXT, lease TEXT, lease_until INTEGER, created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS jobs_queue ON jobs(kind,status,lease_until,created_at);
CREATE INDEX IF NOT EXISTS jobs_project ON jobs(project_id,created_at);
