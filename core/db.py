"""SQLite schema. Production target: PostgreSQL (+pgvector); see PRD doc §5."""
import sqlite3, os, json, datetime

SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS organizations(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL,  -- institute|region|school
  parent_id INTEGER REFERENCES organizations(id), is_demo INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, name TEXT NOT NULL, pw_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK(role IN ('teacher','supervisor','principal','trainer','admin')),
  org_id INTEGER REFERENCES organizations(id), is_demo INTEGER DEFAULT 0,
  created_at TEXT, deleted_at TEXT);
CREATE TABLE IF NOT EXISTS teacher_profiles(
  user_id INTEGER PRIMARY KEY REFERENCES users(id), stage TEXT, subject TEXT, grade TEXT, experience TEXT,
  priority TEXT, consent_at TEXT);
CREATE TABLE IF NOT EXISTS source_documents(
  id INTEGER PRIMARY KEY, title TEXT NOT NULL, filename TEXT UNIQUE, subject TEXT, stage_label TEXT, grade_label TEXT,
  publisher TEXT, license_status TEXT DEFAULT 'غير موثق', source_kind TEXT, source_ref TEXT,
  checksum TEXT, version INTEGER DEFAULT 1, pages INTEGER, empty_pages INTEGER, ingested_at TEXT);
CREATE TABLE IF NOT EXISTS sections(
  id INTEGER PRIMARY KEY, doc_id INTEGER REFERENCES source_documents(id), label TEXT, unit TEXT,
  page_from INTEGER, page_to INTEGER, seg_kind TEXT DEFAULT 'auto');
CREATE TABLE IF NOT EXISTS chunks(
  id INTEGER PRIMARY KEY, doc_id INTEGER REFERENCES source_documents(id), section_id INTEGER REFERENCES sections(id),
  page INTEGER NOT NULL, seq INTEGER NOT NULL, text TEXT NOT NULL, n_chars INTEGER,
  status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','approved_seed','approved','rejected')),
  version INTEGER DEFAULT 1, reviewer_id INTEGER, reviewed_at TEXT, review_note TEXT, quality TEXT DEFAULT 'ok');
CREATE TABLE IF NOT EXISTS chunk_tags(
  chunk_id INTEGER REFERENCES chunks(id) ON DELETE CASCADE, tag_type TEXT, tag_key TEXT,
  source TEXT DEFAULT 'auto', confidence REAL, PRIMARY KEY(chunk_id, tag_type, tag_key));
CREATE TABLE IF NOT EXISTS content_change_log(
  id INTEGER PRIMARY KEY, at TEXT, actor_id INTEGER, entity TEXT, entity_id INTEGER, action TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY, at TEXT, user_id INTEGER REFERENCES users(id), kind TEXT, section_id INTEGER, minutes REAL DEFAULT 0, meta TEXT);
CREATE TABLE IF NOT EXISTS conversations(
  id INTEGER PRIMARY KEY, user_id INTEGER, at TEXT, question TEXT, abstained INTEGER, answer_json TEXT, model TEXT);
CREATE TABLE IF NOT EXISTS citations(
  id INTEGER PRIMARY KEY, conversation_id INTEGER REFERENCES conversations(id), chunk_id INTEGER, chunk_version INTEGER, score REAL);
CREATE TABLE IF NOT EXISTS rehearsals(
  id INTEGER PRIMARY KEY, user_id INTEGER, section_id INTEGER, at TEXT, confidence INTEGER, scenario_key TEXT, scenario_choice INTEGER, minutes REAL);
CREATE TABLE IF NOT EXISTS reflections(
  id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id), section_id INTEGER, at TEXT,
  done_json TEXT, worked TEXT, change TEXT, minutes REAL, share_level TEXT DEFAULT 'private', deleted_at TEXT);
CREATE TABLE IF NOT EXISTS audit_log(
  id INTEGER PRIMARY KEY, at TEXT, actor_id INTEGER, action TEXT, target TEXT, ip TEXT);
CREATE TABLE IF NOT EXISTS ep_profiles(
  user_id INTEGER PRIMARY KEY REFERENCES users(id), stage TEXT, grades TEXT, years TEXT, proficiency TEXT,
  interests TEXT, challenges TEXT, goals TEXT, baseline_conf TEXT, consent_at TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS ep_assess_attempts(
  id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id), attempt_no INTEGER, at TEXT, answers_json TEXT, scores_json TEXT);
CREATE TABLE IF NOT EXISTS ep_module_progress(
  user_id INTEGER REFERENCES users(id), module_id TEXT, started_at TEXT, completed_at TEXT, activity_choice INTEGER,
  activity_correct INTEGER, reflection TEXT, minutes REAL, PRIMARY KEY(user_id, module_id));
CREATE TABLE IF NOT EXISTS ep_sim_attempts(
  id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id), sim_id TEXT, attempt_no INTEGER, at TEXT,
  choice INTEGER, reasoning TEXT, score INTEGER, reflection TEXT);
CREATE TABLE IF NOT EXISTS ep_applications(
  id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id), module_id TEXT, task TEXT, planned_date TEXT,
  strategy TEXT, status TEXT DEFAULT 'planned', observations TEXT, student_response TEXT, challenges TEXT,
  request_feedback INTEGER DEFAULT 0, next_step TEXT, created_at TEXT, done_at TEXT,
  trainer_feedback TEXT, trainer_id INTEGER, feedback_at TEXT);
CREATE TABLE IF NOT EXISTS ep_pilot_config(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS ep_invites(code TEXT PRIMARY KEY, stage TEXT, created_at TEXT, used_by INTEGER, used_at TEXT);
CREATE TABLE IF NOT EXISTS ep_weekly_feedback(
  id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id), week INTEGER, at TEXT, usability INTEGER, relevance INTEGER,
  minutes INTEGER, comment TEXT, UNIQUE(user_id, week));
CREATE TABLE IF NOT EXISTS ep_final_eval(user_id INTEGER PRIMARY KEY REFERENCES users(id), at TEXT, answers_json TEXT, comment TEXT, post_conf TEXT);
CREATE TABLE IF NOT EXISTS ep_issues(
  id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id), at TEXT, category TEXT, page TEXT, description TEXT, status TEXT DEFAULT 'open');
CREATE INDEX IF NOT EXISTS ix_chunks_doc ON chunks(doc_id, page);
CREATE INDEX IF NOT EXISTS ix_events_user ON events(user_id, at);
"""

def now():
    return datetime.datetime.now().replace(microsecond=0).isoformat(sep=' ')

def connect(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    c = sqlite3.connect(path)
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    return c

def audit(c, actor_id, action, target='', ip=''):
    c.execute('INSERT INTO audit_log(at,actor_id,action,target,ip) VALUES(?,?,?,?,?)', (now(), actor_id, action, target, ip))

def log_change(c, actor_id, entity, entity_id, action, detail=''):
    c.execute('INSERT INTO content_change_log(at,actor_id,entity,entity_id,action,detail) VALUES(?,?,?,?,?,?)',
              (now(), actor_id, entity, entity_id, action, detail))
