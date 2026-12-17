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

-- v2 is additive. Databases created without a user_version are v1.
CREATE TABLE IF NOT EXISTS voucher_batches (
  id TEXT PRIMARY KEY,
  request_id TEXT NOT NULL,
  creator INTEGER NOT NULL REFERENCES users(id),
  label TEXT NOT NULL,
  created INTEGER NOT NULL,
  expires INTEGER NOT NULL CHECK(expires > created),
  kind TEXT NOT NULL CHECK(kind IN ('pro','credits')),
  amount INTEGER NOT NULL CHECK((kind='credits' AND amount BETWEEN 1 AND 1000)
    OR (kind='pro' AND amount=1)),
  quantity INTEGER NOT NULL CHECK(quantity BETWEEN 1 AND 100),
  UNIQUE(creator,request_id)
);
CREATE TABLE IF NOT EXISTS vouchers (
  id TEXT PRIMARY KEY,
  batch_id TEXT NOT NULL REFERENCES voucher_batches(id),
  code_digest TEXT NOT NULL UNIQUE,
  suffix TEXT NOT NULL CHECK(length(suffix)=5),
  redeemed_by INTEGER REFERENCES users(id),
  redeemed_at INTEGER,
  revoked_by INTEGER REFERENCES users(id),
  revoked_at INTEGER,
  CHECK((redeemed_by IS NULL) = (redeemed_at IS NULL)),
  CHECK((revoked_by IS NULL) = (revoked_at IS NULL)),
  CHECK(redeemed_at IS NULL OR revoked_at IS NULL)
);
CREATE INDEX IF NOT EXISTS vouchers_batch ON vouchers(batch_id);
CREATE INDEX IF NOT EXISTS vouchers_user ON vouchers(redeemed_by,redeemed_at DESC);
CREATE INDEX IF NOT EXISTS voucher_batches_created ON voucher_batches(created DESC);
CREATE INDEX IF NOT EXISTS attempts_expiry ON attempts(resets);
