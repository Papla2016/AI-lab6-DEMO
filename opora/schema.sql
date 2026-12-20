PRAGMA user_version=1;
CREATE TABLE IF NOT EXISTS users (
 login TEXT PRIMARY KEY, role TEXT NOT NULL, dept TEXT NOT NULL, salt BLOB, digest BLOB,
 active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS sessions (
 token TEXT PRIMARY KEY, login TEXT REFERENCES users, csrf TEXT NOT NULL, expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS audit (
 seq INTEGER PRIMARY KEY, at TEXT, actor TEXT, cid TEXT, action TEXT, result TEXT, detail TEXT
);
CREATE TRIGGER IF NOT EXISTS immutable BEFORE UPDATE ON audit BEGIN SELECT RAISE(ABORT,'audit'); END;
CREATE TRIGGER IF NOT EXISTS permanent BEFORE DELETE ON audit BEGIN SELECT RAISE(ABORT,'audit'); END;
CREATE TABLE IF NOT EXISTS cases (
 id TEXT PRIMARY KEY, dept TEXT, event TEXT, contact TEXT, description TEXT, received TEXT,
 event_from TEXT, event_to TEXT, owner TEXT REFERENCES users, stage INTEGER DEFAULT 1,
 rev INTEGER DEFAULT 1, status TEXT DEFAULT 'Принято', expert TEXT REFERENCES users,
 sample INTEGER, deductible INTEGER, property TEXT, created TEXT
);
CREATE TABLE IF NOT EXISTS tasks (
 id INTEGER PRIMARY KEY, cid TEXT REFERENCES cases, title TEXT, assignee TEXT, created TEXT, resolution TEXT
);
