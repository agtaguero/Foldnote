CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY,
  email TEXT UNIQUE NOT NULL,
  password TEXT NOT NULL,
  role TEXT NOT NULL DEFAULT 'user' CHECK(role IN ('user','admin')),
  disabled INTEGER NOT NULL DEFAULT 0 CHECK(disabled IN (0,1)),
  plan TEXT NOT NULL DEFAULT 'free' CHECK(plan IN ('free','pro')),
  period_end INTEGER NOT NULL,
  remaining INTEGER NOT NULL CHECK (remaining >= 0),
  bonus INTEGER NOT NULL DEFAULT 0 CHECK (bonus >= 0),
  created INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
  token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  expires INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS sessions_uid ON sessions(user_id);
CREATE TABLE IF NOT EXISTS attempts (
  key TEXT PRIMARY KEY, count INTEGER NOT NULL, resets INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS jobs (
  id TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
  request_id TEXT NOT NULL, mode TEXT NOT NULL, engine TEXT NOT NULL,
  period_end INTEGER NOT NULL, plan TEXT NOT NULL, source TEXT NOT NULL CHECK (source IN ('remaining','bonus')),
  status TEXT NOT NULL CHECK(status IN ('running','done','failed','deleted')),
  title TEXT, result TEXT, created INTEGER NOT NULL,
  UNIQUE (user_id, request_id)
);
CREATE INDEX IF NOT EXISTS jobs_history ON jobs(user_id,created DESC);
CREATE INDEX IF NOT EXISTS jobs_recovery ON jobs(status,created);
CREATE TABLE IF NOT EXISTS orders (
  id TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
  plan TEXT NOT NULL, amount INTEGER NOT NULL, currency TEXT NOT NULL,
  status TEXT NOT NULL CHECK(status IN ('pending','paid','expired','cancelled')),
  created INTEGER NOT NULL, paid INTEGER, event_id TEXT UNIQUE
);
CREATE INDEX IF NOT EXISTS orders_uid ON orders(user_id,created DESC);
CREATE TABLE IF NOT EXISTS audit (
  id INTEGER PRIMARY KEY, actor INTEGER REFERENCES users(id),
  target INTEGER REFERENCES users(id), action TEXT NOT NULL, value INTEGER, created INTEGER NOT NULL
);
