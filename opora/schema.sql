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
CREATE TABLE IF NOT EXISTS inbound(source TEXT, ext TEXT, hash TEXT, raw TEXT, cid TEXT REFERENCES cases, PRIMARY KEY(source,ext));
CREATE TABLE IF NOT EXISTS policies(cid TEXT PRIMARY KEY REFERENCES cases, number TEXT UNIQUE, version TEXT, body TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS inspections(id INTEGER PRIMARY KEY, cid TEXT REFERENCES cases, stage INTEGER, expert TEXT, at TEXT, body TEXT);
CREATE TABLE IF NOT EXISTS calculations(id INTEGER PRIMARY KEY, cid TEXT REFERENCES cases, stage INTEGER, act INTEGER REFERENCES inspections, author TEXT, at TEXT, body TEXT, gross INTEGER, fee INTEGER, total INTEGER, delta INTEGER);
CREATE TABLE IF NOT EXISTS decisions(calc INTEGER PRIMARY KEY REFERENCES calculations, actor TEXT, at TEXT, verdict TEXT, comment TEXT, route TEXT);
CREATE TABLE IF NOT EXISTS files(id INTEGER PRIMARY KEY, cid TEXT REFERENCES cases, name TEXT, sha TEXT, kind TEXT, actor TEXT, at TEXT, stage INTEGER, UNIQUE(cid,sha));
CREATE TABLE IF NOT EXISTS balances(cid TEXT REFERENCES cases, component TEXT, value INTEGER CHECK (value>=0), PRIMARY KEY(cid,component));
CREATE TABLE IF NOT EXISTS ledger(id INTEGER PRIMARY KEY, cid TEXT REFERENCES cases, stage INTEGER, component TEXT, kind TEXT, amount INTEGER, before INTEGER, after INTEGER, actor TEXT, reason TEXT, effective TEXT, registered TEXT, operation TEXT, UNIQUE(operation,cid,component));
CREATE TABLE IF NOT EXISTS allocations(id INTEGER PRIMARY KEY, calc INTEGER REFERENCES calculations, recipient TEXT, basis TEXT, share TEXT, amount INTEGER, actor TEXT, UNIQUE(calc,recipient));
CREATE TABLE IF NOT EXISTS orders(
 id INTEGER PRIMARY KEY,cid TEXT REFERENCES cases,stage INTEGER, allocation INTEGER REFERENCES allocations, component TEXT, amount INTEGER CHECK(amount>0), recipient TEXT, account TEXT, creator TEXT, verifier TEXT, previous INTEGER UNIQUE REFERENCES orders, version INTEGER, state TEXT, op TEXT UNIQUE, reason TEXT, at TEXT, sent TEXT, paid TEXT);
CREATE TABLE IF NOT EXISTS order_intents(
 intent TEXT PRIMARY KEY NOT NULL, actor TEXT NOT NULL REFERENCES users, cid TEXT NOT NULL REFERENCES cases,
 fingerprint TEXT NOT NULL, oid INTEGER NOT NULL UNIQUE REFERENCES orders
);
CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY,reference TEXT UNIQUE, oid INTEGER REFERENCES orders, payload TEXT, result TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS closings(cid TEXT REFERENCES cases, stage INTEGER, at TEXT, actor TEXT, conclusion TEXT, paid INTEGER, PRIMARY KEY(cid,stage));
CREATE TABLE IF NOT EXISTS bills(id INTEGER PRIMARY KEY, ref TEXT UNIQUE, cid TEXT REFERENCES cases, other TEXT REFERENCES cases, amount INTEGER, first INTEGER, rule TEXT, actor TEXT, approver TEXT, oid INTEGER REFERENCES orders, created TEXT);
CREATE TABLE IF NOT EXISTS reviews(id INTEGER PRIMARY KEY,cid TEXT REFERENCES cases,stage INTEGER,actor TEXT,at TEXT,question TEXT,reviewer TEXT REFERENCES users,file INTEGER REFERENCES files,representative TEXT,expires TEXT,UNIQUE(cid,stage));
CREATE TABLE IF NOT EXISTS letters(id INTEGER PRIMARY KEY,cid TEXT REFERENCES cases,stage INTEGER,actor TEXT,at TEXT,address TEXT,body TEXT,kind TEXT);
CREATE TABLE IF NOT EXISTS disputes(id INTEGER PRIMARY KEY, cid TEXT REFERENCES cases, calc INTEGER REFERENCES calculations, position INTEGER, question TEXT, created TEXT, reviewer TEXT, finding TEXT, evidence INTEGER REFERENCES files, ruling TEXT, manager TEXT, response INTEGER REFERENCES letters);
CREATE TABLE IF NOT EXISTS revocations(cid TEXT REFERENCES cases,stage INTEGER,actor TEXT,at TEXT,reason TEXT,PRIMARY KEY(cid,stage));
CREATE TABLE IF NOT EXISTS recoveries(id INTEGER PRIMARY KEY, cid TEXT REFERENCES cases, payment INTEGER UNIQUE REFERENCES orders, debtor TEXT, amount INTEGER, basis TEXT, actor TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS receipts(id INTEGER PRIMARY KEY,cid TEXT REFERENCES cases,ref TEXT UNIQUE,amount INTEGER,effective TEXT,registered TEXT,actor TEXT,recovery INTEGER REFERENCES recoveries,allocated TEXT,allocator TEXT);
CREATE TABLE IF NOT EXISTS reports(id INTEGER PRIMARY KEY,cid TEXT REFERENCES cases,actor TEXT,created TEXT,cutoff TEXT,mode TEXT,body TEXT);
CREATE INDEX IF NOT EXISTS idx_case_files ON files(cid);
CREATE INDEX IF NOT EXISTS idx_ledger_case ON ledger(cid);
CREATE INDEX IF NOT EXISTS idx_audit_case ON audit(cid,seq);
CREATE TABLE IF NOT EXISTS participants(id INTEGER PRIMARY KEY,cid TEXT REFERENCES cases, person TEXT, role TEXT, basis TEXT, since TEXT, until_date TEXT);
CREATE TABLE IF NOT EXISTS amendments(id INTEGER PRIMARY KEY,cid TEXT REFERENCES cases, file INTEGER REFERENCES files, object TEXT, impact TEXT, actor TEXT, at TEXT, result TEXT, resolved_by TEXT);
CREATE TABLE IF NOT EXISTS attachments_checked(calc INTEGER REFERENCES calculations, document INTEGER REFERENCES files, PRIMARY KEY(calc,document));
CREATE TABLE IF NOT EXISTS payee_rights(
 id INTEGER PRIMARY KEY, calc INTEGER NOT NULL REFERENCES calculations, participant INTEGER NOT NULL REFERENCES participants,
 file INTEGER NOT NULL REFERENCES files, share TEXT NOT NULL, actor TEXT NOT NULL REFERENCES users, at TEXT NOT NULL,
 reason TEXT NOT NULL, revoked TEXT, revoked_by TEXT REFERENCES users, revocation TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS active_right ON payee_rights(calc,participant) WHERE revoked IS NULL;
CREATE TABLE IF NOT EXISTS allocation_rights(
 allocation INTEGER PRIMARY KEY REFERENCES allocations, entitlement INTEGER NOT NULL UNIQUE REFERENCES payee_rights
);
CREATE TABLE IF NOT EXISTS work_items(
 id INTEGER PRIMARY KEY, cid TEXT NOT NULL REFERENCES cases, title TEXT NOT NULL,
 assignee TEXT NOT NULL REFERENCES users, due TEXT NOT NULL, creator TEXT NOT NULL REFERENCES users,
 created TEXT NOT NULL, resolution TEXT, completed TEXT, completed_by TEXT REFERENCES users
);
CREATE INDEX IF NOT EXISTS work_case ON work_items(cid,completed);
CREATE INDEX IF NOT EXISTS orders_case ON orders(cid,stage);
CREATE INDEX IF NOT EXISTS calc_case ON calculations(cid,stage);
CREATE INDEX IF NOT EXISTS receipts_case ON receipts(cid);
CREATE INDEX IF NOT EXISTS case_scope ON cases(dept,status);
CREATE INDEX IF NOT EXISTS case_time ON cases(dept,received);
CREATE TABLE IF NOT EXISTS bank_queue(
 oid INTEGER PRIMARY KEY REFERENCES orders, scenario TEXT NOT NULL, state TEXT NOT NULL,
 created TEXT NOT NULL, last_attempt TEXT, attempts INTEGER NOT NULL DEFAULT 0,
 accepted INTEGER NOT NULL DEFAULT 0, processed INTEGER NOT NULL DEFAULT 0, error TEXT,
 retry_at INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS queued_bank ON bank_queue(state,retry_at);
CREATE TABLE IF NOT EXISTS bank_attempts(
 id INTEGER PRIMARY KEY, oid INTEGER NOT NULL REFERENCES orders, at TEXT NOT NULL, result TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS bank_returns(
 oid INTEGER PRIMARY KEY REFERENCES orders, amount INTEGER NOT NULL CHECK(amount>0),
 reference TEXT UNIQUE NOT NULL, effective TEXT NOT NULL, registered TEXT NOT NULL
);
-- Older workspaces stored one unique policy number per case. Keep the original table for migration.
CREATE TABLE IF NOT EXISTS case_contracts(
 cid TEXT PRIMARY KEY REFERENCES cases, number TEXT NOT NULL, version TEXT NOT NULL,
 body TEXT NOT NULL, at TEXT NOT NULL
);
INSERT OR IGNORE INTO case_contracts(cid,number,version,body,at) SELECT cid,number,version,body,at FROM policies;
CREATE INDEX IF NOT EXISTS contracts_number ON case_contracts(number);
CREATE INDEX IF NOT EXISTS cases_event ON cases(event);
CREATE TABLE IF NOT EXISTS event_history(
 id INTEGER PRIMARY KEY, cid TEXT NOT NULL REFERENCES cases, source TEXT NOT NULL REFERENCES cases,
 previous TEXT NOT NULL, current TEXT NOT NULL, actor TEXT NOT NULL, reason TEXT NOT NULL, at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS exposure(
 calc INTEGER PRIMARY KEY REFERENCES calculations, number TEXT NOT NULL, prior_gross INTEGER NOT NULL,
 committed INTEGER NOT NULL, ceiling INTEGER NOT NULL, remaining_fee INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS file_versions(
 id INTEGER PRIMARY KEY REFERENCES files, previous INTEGER NOT NULL UNIQUE REFERENCES files,
 version INTEGER NOT NULL CHECK(version>1), reason TEXT NOT NULL, CHECK(id>previous));

CREATE TABLE IF NOT EXISTS reversals(original INTEGER PRIMARY KEY REFERENCES ledger, inverse TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS overpayments(recovery INTEGER PRIMARY KEY REFERENCES recoveries, file INTEGER NOT NULL REFERENCES files);
CREATE TABLE IF NOT EXISTS reconciliations(id INTEGER PRIMARY KEY,cid TEXT NOT NULL REFERENCES cases,
  rev INTEGER NOT NULL,actor TEXT NOT NULL REFERENCES users,at TEXT NOT NULL,body TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_reconcile_case ON reconciliations(cid);

CREATE TABLE IF NOT EXISTS handovers(
 id INTEGER PRIMARY KEY, cid TEXT NOT NULL REFERENCES cases, stage INTEGER NOT NULL,
 previous TEXT REFERENCES users, assignee TEXT NOT NULL REFERENCES users,
 actor TEXT NOT NULL REFERENCES users, at TEXT NOT NULL, reason TEXT NOT NULL,
 accepted TEXT, confirmation TEXT);
CREATE INDEX IF NOT EXISTS idx_handover_case ON handovers(cid,id);
CREATE TABLE IF NOT EXISTS visits(
 id INTEGER PRIMARY KEY,cid TEXT NOT NULL REFERENCES cases,stage INTEGER NOT NULL,
 expert TEXT NOT NULL REFERENCES users, actor TEXT NOT NULL REFERENCES users, at TEXT NOT NULL,
 start TEXT NOT NULL,end TEXT NOT NULL,start_utc TEXT NOT NULL,end_utc TEXT NOT NULL,reason TEXT NOT NULL,
 confirmed TEXT, state TEXT NOT NULL,cancellation TEXT,ended TEXT,ended_by TEXT REFERENCES users);
CREATE UNIQUE INDEX IF NOT EXISTS active_visit ON visits(cid) WHERE ended IS NULL;

CREATE TABLE IF NOT EXISTS route_history(calc INTEGER PRIMARY KEY REFERENCES decisions, body TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS deliveries(
 id INTEGER PRIMARY KEY, cid TEXT NOT NULL REFERENCES cases, source TEXT NOT NULL,
 external TEXT NOT NULL, actor TEXT NOT NULL REFERENCES users, at TEXT NOT NULL,
 raw TEXT NOT NULL, normalized TEXT NOT NULL, body TEXT NOT NULL, result TEXT NOT NULL,
 reviewer TEXT REFERENCES users, reviewed TEXT, choice TEXT, reason TEXT);
CREATE INDEX IF NOT EXISTS deliveries_case ON deliveries(cid,id);
CREATE TABLE IF NOT EXISTS inquiries(
 id TEXT PRIMARY KEY,dept TEXT NOT NULL, external TEXT NOT NULL,actor TEXT NOT NULL REFERENCES users,
 registered TEXT NOT NULL,text TEXT NOT NULL, resolution TEXT, resolver TEXT REFERENCES users,
 resolved TEXT, UNIQUE(dept,external));
