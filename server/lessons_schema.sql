-- CamJr lessons database (Cloudflare D1, binding LESSONS). Separate from the accounts database.
-- The Studio publishes into it ("Publish to server"). Nothing here is about a student.
-- Files are stored in chunks (part) so no single value is large; a publish is staged under a new version and only
-- becomes the live one when it is committed, so a failed upload never leaves half a lesson set.

CREATE TABLE IF NOT EXISTS lesson_meta (
  id               INTEGER PRIMARY KEY CHECK (id = 1),
  version          INTEGER NOT NULL,          -- the live content version
  published_at     INTEGER NOT NULL,
  objectives       INTEGER NOT NULL,
  template_version TEXT,
  counts           TEXT                       -- JSON: what was published (examples, scope items ...)
);

CREATE TABLE IF NOT EXISTS lesson_staging (
  version    INTEGER PRIMARY KEY,
  started_at INTEGER NOT NULL
);

-- kind: 'charter' (the teaching wording, one file), 'menu' (the topic list learners' computers get, one file) or 'objective' (name = the objective code).
CREATE TABLE IF NOT EXISTS lesson_blob (
  version INTEGER NOT NULL,
  kind    TEXT NOT NULL,
  name    TEXT NOT NULL,
  seq     INTEGER NOT NULL,
  part    TEXT NOT NULL,
  PRIMARY KEY (version, kind, name, seq)
);

CREATE TABLE IF NOT EXISTS lesson_index (
  version INTEGER NOT NULL,
  lo_code TEXT NOT NULL,
  subject TEXT NOT NULL,
  PRIMARY KEY (version, lo_code)
);

-- 14 Dec 2026: parts Studio publishes on their own. They do not belong to a lessons version and survive a lessons publish.
CREATE TABLE IF NOT EXISTS instruction_part (
  part         TEXT NOT NULL,          -- 'rules' or 'persona'
  version      INTEGER NOT NULL,       -- the highest is live; the last few are kept so a publish can be undone
  body         TEXT NOT NULL,          -- JSON
  published_at INTEGER NOT NULL,
  PRIMARY KEY (part, version)
);

CREATE TABLE IF NOT EXISTS topic_notes (
  lo_code      TEXT PRIMARY KEY,
  body         TEXT NOT NULL,          -- JSON: {notes, top, add}
  mark         TEXT NOT NULL,          -- Studio's fingerprint of what it sent
  published_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS topic_history (
  batch        INTEGER NOT NULL,       -- one press of "Publish lesson notes"; the highest can be undone
  lo_code      TEXT NOT NULL,
  body         TEXT,                   -- what the topic held before that publish; NULL = nothing
  mark         TEXT,
  published_at INTEGER,
  PRIMARY KEY (batch, lo_code)
);

CREATE TABLE IF NOT EXISTS picture_file (
  id   TEXT PRIMARY KEY,               -- made from the picture's bytes
  data TEXT NOT NULL                   -- base64 JPEG
);

-- 21 Dec 2026: the content pack for the website (the pack the Windows app installs), as base64 text in chunks.
-- Studio uploads it under a new upload number; the commit makes it the live one (pack_meta.version = the upload number).
CREATE TABLE IF NOT EXISTS pack_meta (
  id           INTEGER PRIMARY KEY CHECK (id = 1),
  version      INTEGER NOT NULL,
  sha256       TEXT NOT NULL,           -- of the zip
  size         INTEGER NOT NULL,        -- bytes of the zip
  chunks       INTEGER NOT NULL,
  published_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS pack_chunk (
  upload INTEGER NOT NULL,
  seq    INTEGER NOT NULL,
  data   TEXT NOT NULL,
  PRIMARY KEY (upload, seq)
);
