-- Stage 9 credits server: database (Cloudflare D1, which is SQLite).
-- Money is always whole paise (100 paise = 1 rupee), never fractions.

CREATE TABLE IF NOT EXISTS accounts (
  id          TEXT PRIMARY KEY,              -- shown to people, e.g. S9-7KQM-2XDA
  created_at  INTEGER NOT NULL,              -- unix seconds
  balance     INTEGER NOT NULL DEFAULT 0,    -- paise
  last_seen   INTEGER,
  app_version TEXT,
  note        TEXT                           -- the owner's own note (family name, school)
);

-- The computer IDs an account was seen with. Each kind is a salted hash; the raw IDs never reach the server.
-- kind: 'win' = Windows install ID, 'board' = motherboard ID.
CREATE TABLE IF NOT EXISTS devices (
  kind        TEXT NOT NULL,
  hash        TEXT NOT NULL,
  account_id  TEXT NOT NULL REFERENCES accounts(id),
  first_seen  INTEGER NOT NULL,
  PRIMARY KEY (kind, hash)
);

-- Every change of a balance, for ever. kind: starter, admin, topup, chat, voice.
-- A chat row is written as 'held' before the AI is asked and becomes 'done' (or 'released') after.
CREATE TABLE IF NOT EXISTS ledger (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  account_id  TEXT NOT NULL REFERENCES accounts(id),
  at          INTEGER NOT NULL,
  kind        TEXT NOT NULL,
  amount      INTEGER NOT NULL,               -- paise, + adds to the balance, - takes away
  status      TEXT NOT NULL DEFAULT 'done',   -- done, held, released
  level       TEXT,
  model       TEXT,
  cost_usd    REAL,                           -- what OpenRouter charged us
  tokens_in   INTEGER,
  tokens_out  INTEGER,
  reason      TEXT
);
CREATE INDEX IF NOT EXISTS ledger_account_at ON ledger(account_id, at);

-- One row: the owner's settings as JSON (levels and models, margin, rupees per dollar, starter credit).
CREATE TABLE IF NOT EXISTS settings (
  id    INTEGER PRIMARY KEY CHECK (id = 1),
  json  TEXT NOT NULL
);

-- 0.16.8: learners top up their credit with UPI through Razorpay payment links (owner, 5 Dec 2026).
-- One row per link the app asked for. Credit is added exactly once, when Razorpay says it was paid
-- (its webhook, or the app asking "has it been paid?"), in the same transaction that marks the row paid.
CREATE TABLE IF NOT EXISTS topups (
  id          TEXT PRIMARY KEY,              -- Razorpay payment link id, plink_...
  account_id  TEXT NOT NULL REFERENCES accounts(id),
  amount      INTEGER NOT NULL,              -- paise
  status      TEXT NOT NULL DEFAULT 'created', -- created, paid, expired, cancelled
  created_at  INTEGER NOT NULL,
  paid_at     INTEGER,
  payment_id  TEXT,                          -- Razorpay payment id, pay_...
  url         TEXT                           -- the link the learner opens or scans
);
CREATE INDEX IF NOT EXISTS topups_account ON topups(account_id, created_at);

-- 0.16.8: accounts the owner has paused (no tutor messages, no top-ups) until unpaused.
CREATE TABLE IF NOT EXISTS blocked (
  account_id  TEXT PRIMARY KEY REFERENCES accounts(id),
  at          INTEGER NOT NULL,
  reason      TEXT
);

-- 0.17.0 (item G, 6 Dec 2026): parents sign in with Google, add their child, give consent, link computers.
-- The credit account (accounts) is the student's. A computer is linked to a student by a row in links.

-- The parent or guardian. Only what Google gives for "openid email profile".
CREATE TABLE IF NOT EXISTS parents (
  id          TEXT PRIMARY KEY,              -- p + 16 hex
  google_sub  TEXT NOT NULL UNIQUE,
  email       TEXT NOT NULL,
  name        TEXT,
  created_at  INTEGER NOT NULL,
  last_login  INTEGER
);

-- One row per child, tied to the credit account. Withdrawing consent blanks first_name and birth_year.
CREATE TABLE IF NOT EXISTS students (
  account_id    TEXT PRIMARY KEY REFERENCES accounts(id),
  parent_id     TEXT NOT NULL REFERENCES parents(id),
  first_name    TEXT NOT NULL,
  birth_year    INTEGER,
  grade         TEXT,
  guardian_self INTEGER NOT NULL DEFAULT 0,  -- 1 = an adult learner who is their own guardian
  created_at    INTEGER NOT NULL,
  withdrawn_at  INTEGER
);
CREATE INDEX IF NOT EXISTS students_parent ON students(parent_id);

-- The proof of consent. Kept after withdrawal (with the time it was withdrawn) as the record that it was asked for.
-- status: agreed (ticked, payment not made yet), active (paid), withdrawn.
CREATE TABLE IF NOT EXISTS consents (
  id             INTEGER PRIMARY KEY AUTOINCREMENT,
  account_id     TEXT NOT NULL REFERENCES accounts(id),
  parent_id      TEXT NOT NULL REFERENCES parents(id),
  notice_version TEXT NOT NULL,
  status         TEXT NOT NULL DEFAULT 'agreed',
  agreed_at      INTEGER NOT NULL,
  link_id        TEXT,                       -- the Razorpay payment link of the consent payment
  activated_at   INTEGER,
  withdrawn_at   INTEGER
);
CREATE INDEX IF NOT EXISTS consents_account ON consents(account_id);
CREATE INDEX IF NOT EXISTS consents_link ON consents(link_id);

-- The computers linked to a student (at most 3 at a time). Hashes as in devices. removed_at set = no longer linked.
CREATE TABLE IF NOT EXISTS links (
  id          TEXT PRIMARY KEY,              -- L + 16 hex; the computer's token is made from it
  account_id  TEXT NOT NULL REFERENCES accounts(id),
  label       TEXT,
  win_hash    TEXT,
  board_hash  TEXT,
  linked_at   INTEGER NOT NULL,
  last_seen   INTEGER,
  removed_at  INTEGER,
  removed_by  TEXT                           -- parent, owner, replaced, withdrawn, browser
);
CREATE INDEX IF NOT EXISTS links_account ON links(account_id);
CREATE INDEX IF NOT EXISTS links_win ON links(win_hash);
CREATE INDEX IF NOT EXISTS links_board ON links(board_hash);

-- A Google sign-in in progress. The app holds the poll key; only its hash is stored here.
CREATE TABLE IF NOT EXISTS signins (
  id          TEXT PRIMARY KEY,
  key_hash    TEXT NOT NULL,
  nonce       TEXT NOT NULL,
  status      TEXT NOT NULL DEFAULT 'pending', -- pending, done, used, failed
  parent_id   TEXT,
  error       TEXT,
  created_at  INTEGER NOT NULL
);

-- An old computer account (made before accounts existed) whose credit moved to a student. Once only.
CREATE TABLE IF NOT EXISTS claims (
  legacy_id   TEXT PRIMARY KEY REFERENCES accounts(id),
  student_id  TEXT NOT NULL REFERENCES accounts(id),
  amount      INTEGER NOT NULL,
  at          INTEGER NOT NULL
);

-- ---------------------------------------------------------------- CamJr Studio (10 Dec 2026)
-- Who may use Studio's AI and publishing. roles is a JSON list, e.g. ["subject_expert"].
CREATE TABLE IF NOT EXISTS studio_users (
  email    TEXT PRIMARY KEY,
  name     TEXT,
  roles    TEXT NOT NULL,
  active   INTEGER NOT NULL DEFAULT 1,
  added_at INTEGER NOT NULL
);

-- One row per AI call from Studio: the money log. Nothing of what was sent or answered is kept.
CREATE TABLE IF NOT EXISTS studio_usage (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  at          INTEGER NOT NULL,
  email       TEXT NOT NULL,
  task        TEXT NOT NULL,
  file        TEXT,
  subject     TEXT,
  model       TEXT,
  pages       INTEGER,
  tokens_in   INTEGER,
  tokens_out  INTEGER,
  cost_usd    REAL NOT NULL DEFAULT 0,
  inr_per_usd REAL NOT NULL,
  status      TEXT NOT NULL DEFAULT 'held',   -- held, done, released
  reason      TEXT
);
CREATE INDEX IF NOT EXISTS studio_usage_at ON studio_usage(at);

-- One row: monthly spending cap, models per task, what each role may do.
CREATE TABLE IF NOT EXISTS studio_conf (
  id   INTEGER PRIMARY KEY CHECK (id = 1),
  json TEXT NOT NULL
);

-- The owner's Google Drive, for the shared Studio files (drive.js). The permission is stored encrypted.
CREATE TABLE IF NOT EXISTS studio_drive (
  id           INTEGER PRIMARY KEY CHECK (id = 1),
  email        TEXT NOT NULL,
  folder       TEXT NOT NULL,
  token        TEXT NOT NULL,
  connected_at INTEGER NOT NULL
);

-- Extra facts about a learner's charged message, for the accounts: the rupee rate of that day and the topic.
CREATE TABLE IF NOT EXISTS usage_meta (
  ledger_id   INTEGER PRIMARY KEY,
  inr_per_usd REAL NOT NULL,
  topic       TEXT
);

-- 0.38.0: the welcome offer, once per parent, UPI ID and computer (unique keys). Scrambled values only.
CREATE TABLE IF NOT EXISTS welcome_offers (
  parent_id   TEXT PRIMARY KEY REFERENCES parents(id),
  vpa_hash    TEXT NOT NULL UNIQUE,
  win_hash    TEXT UNIQUE,
  board_hash  TEXT UNIQUE,
  account_id  TEXT NOT NULL REFERENCES accounts(id),
  payment_id  TEXT,
  amount      INTEGER NOT NULL,              -- paise added on top of the consent payment
  at          INTEGER NOT NULL,
  removed_at  INTEGER                        -- the payment was refunded
);

-- 0.43.0: a lesson question a learner marked as wrong. The account is kept only to limit how many one can send.
CREATE TABLE IF NOT EXISTS learner_reports (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  at         INTEGER NOT NULL,
  account_id TEXT NOT NULL,
  subject    TEXT NOT NULL,
  lo_code    TEXT NOT NULL,
  question   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS learner_reports_account ON learner_reports(account_id, at);

-- 0.58.0: credits kept aside for a Generate QP paper, so lessons can't use them up halfway through it. Not a change
-- of balance: the balance stays as it is, and other messages may only use what is not kept aside. left goes down as
-- the paper's own requests are charged; the row goes when the paper is marked or thrown away, or after 14 days.
CREATE TABLE IF NOT EXISTS paper_holds (
  id          TEXT PRIMARY KEY,
  account_id  TEXT NOT NULL REFERENCES accounts(id),
  left        INTEGER NOT NULL,              -- paise
  created_at  INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS paper_holds_account ON paper_holds(account_id);

-- Records on the server, slice 1 (owner, 20 Dec 2026: progress and marks live on the server for Windows, Mac and web).
-- Kept per student account, never the child's typed questions or the tutor's replies. Switched off by the records_enabled
-- setting. Deleted at once when a parent takes consent back (parentWithdraw); the 2-year deletion job comes later.
-- Slice 1 stores what the app sends. The rules that work the numbers out move to the server in slice 2.
CREATE TABLE IF NOT EXISTS lo_progress (
  account_id        TEXT NOT NULL REFERENCES accounts(id),
  lo_code           TEXT NOT NULL,                -- the published menu's objective code
  status            TEXT NOT NULL DEFAULT 'not_started',   -- not_started, introduced, practising, demonstrated_understanding, needs_review
  mastery_stage     TEXT NOT NULL DEFAULT 'none',          -- none, provisional, confirmed
  activity_count    INTEGER NOT NULL DEFAULT 0,
  evidence_count    INTEGER NOT NULL DEFAULT 0,
  total_time_sec    INTEGER NOT NULL DEFAULT 0,
  last_activity_at  INTEGER,
  last_evidence_at  INTEGER,
  latest_score_pct  REAL,
  overall_score_pct REAL,
  provisional_at    INTEGER,
  confirmed_at      INTEGER,
  ever_confirmed    INTEGER NOT NULL DEFAULT 0,
  retention_status  TEXT NOT NULL DEFAULT 'n/a',           -- n/a, scheduled, due, retained, declined
  retention_days    INTEGER,
  next_review_at    INTEGER,
  consecutive_low   INTEGER NOT NULL DEFAULT 0,
  conflict_flag     INTEGER NOT NULL DEFAULT 0,
  pending_reviews   INTEGER NOT NULL DEFAULT 0,
  status_reason     TEXT,
  rule_version      TEXT,
  updated_at        INTEGER NOT NULL,
  PRIMARY KEY (account_id, lo_code)
);

CREATE TABLE IF NOT EXISTS study_sessions (
  ref           TEXT PRIMARY KEY,                -- S + 16 hex
  account_id    TEXT NOT NULL REFERENCES accounts(id),
  subject       TEXT NOT NULL,                   -- MATH, ENG, SCI
  session_type  TEXT NOT NULL,                   -- tutoring, practice, diagnosis, reassessment, retrieval
  status        TEXT NOT NULL DEFAULT 'prepared', -- prepared, in_progress, awaiting_report, completed, partial, abandoned
  plan_json     TEXT,
  summary_json  TEXT,
  started_at    INTEGER,
  ended_at      INTEGER,
  total_time_sec INTEGER,
  created_at    INTEGER NOT NULL,
  updated_at    INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS study_sessions_account ON study_sessions(account_id, created_at);

CREATE TABLE IF NOT EXISTS study_session_objectives (
  session_ref TEXT NOT NULL REFERENCES study_sessions(ref),
  lo_code     TEXT NOT NULL,
  role        TEXT NOT NULL DEFAULT 'primary',   -- primary, prerequisite, retrieval
  PRIMARY KEY (session_ref, lo_code)
);

-- A copy of one child's study records for the website, so progress follows the child to another browser (interim, 22 Dec 2026:
-- the browser keeps the working copy; this is deleted with the child). One row per child, at most 1.5 million characters.
CREATE TABLE IF NOT EXISTS records_snapshot (
  account_id  TEXT PRIMARY KEY REFERENCES accounts(id),
  data        TEXT NOT NULL,
  size        INTEGER NOT NULL,
  updated_at  INTEGER NOT NULL
);
