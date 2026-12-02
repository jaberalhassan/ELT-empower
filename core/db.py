"""SQLite schema. Production target: PostgreSQL (+pgvector); see PRD doc §5."""
import sqlite3, os, json, datetime, re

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

def pg_url():
    """Postgres connection string from the environment (Vercel/Supabase sets POSTGRES_URL). None -> SQLite."""
    u = os.environ.get('DATABASE_URL') or os.environ.get('POSTGRES_URL')
    if not u:
        return None
    from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
    sp = urlsplit(u)
    q = dict(parse_qsl(sp.query)); keep = {'sslmode': q.get('sslmode', 'require')}  # drop provider-specific params libpq rejects
    return urlunsplit((sp.scheme.replace('postgres://', 'postgresql://'), sp.netloc, sp.path, urlencode(keep), ''))


_ID_TABLES = set(re.findall(r'CREATE TABLE IF NOT EXISTS (\w+)\(\s*id INTEGER PRIMARY KEY', SCHEMA))


class Row(dict):
    """dict row that also supports row[0] like sqlite3.Row."""
    def __getitem__(self, k):
        return list(self.values())[k] if isinstance(k, int) else dict.__getitem__(self, k)


def _row_factory(cursor):
    names = [c.name for c in cursor.description] if cursor.description else []
    return lambda vals: Row(zip(names, vals))


def _translate(sql):
    out, q = [], None
    for ch in sql:
        if q:
            out.append('%%' if ch == '%' else ch)
            if ch == q: q = None
        elif ch in ("'", '"'):
            q = ch; out.append(ch)
        elif ch == '?': out.append('%s')
        elif ch == '%': out.append('%%')
        else: out.append(ch)
    return ''.join(out)


class _Cur:
    def __init__(self, cur, lastrowid=None):
        self._c, self.lastrowid = cur, lastrowid
    def fetchone(self): return self._c.fetchone()
    def fetchall(self): return self._c.fetchall()
    def __iter__(self): return iter(self._c)
    @property
    def rowcount(self): return self._c.rowcount


class PGConn:
    """Small adapter so the app's SQLite-style SQL (?, lastrowid, INSERT OR IGNORE, row[0]) runs on Postgres."""
    def __init__(self, raw):
        self.raw, self.hold = raw, False
    def execute(self, sql, params=()):
        sql = _translate(sql); ret = False
        m = re.match(r'\s*INSERT\s+OR\s+IGNORE\s+INTO', sql, re.I)
        if m:
            sql = re.sub(r'INSERT\s+OR\s+IGNORE\s+INTO', 'INSERT INTO', sql, count=1, flags=re.I).rstrip().rstrip(';') + ' ON CONFLICT DO NOTHING'
        m = re.match(r'\s*INSERT\s+INTO\s+(\w+)', sql, re.I)
        if m and m.group(1).lower() in _ID_TABLES and 'RETURNING' not in sql.upper():
            sql += ' RETURNING id'; ret = True
        cur = self.raw.execute(sql, tuple(params) if params is not None else ())
        return _Cur(cur, cur.fetchone()['id'] if ret else None)
    def commit(self):
        if not self.hold: self.raw.commit()
    def rollback(self): self.raw.rollback()
    def close(self): self.raw.close()
    def begin_init(self):
        """Serialise first-run setup across serverless instances; commits are deferred until end_init()."""
        self.hold = True
        self.raw.execute('SELECT pg_advisory_xact_lock(424242)')
    def end_init(self):
        self.hold = False; self.raw.commit()


_PG_READY = set()


def _pg_schema_sql():
    s = re.sub(r'(?m)^PRAGMA[^\n]*\n', '', SCHEMA)
    s = re.sub(r'\bid INTEGER PRIMARY KEY', 'id SERIAL PRIMARY KEY', s)
    return s.replace(' REAL', ' DOUBLE PRECISION')


def connect(path):
    url = pg_url()
    if url:
        import psycopg
        raw = psycopg.connect(url, row_factory=_row_factory, prepare_threshold=None)
        from psycopg.types.numeric import FloatLoader
        raw.adapters.register_loader('numeric', FloatLoader)  # AVG() etc. as float, like SQLite
        c = PGConn(raw)
        if url not in _PG_READY:
            c.begin_init()
            for stmt in [x.strip() for x in _pg_schema_sql().split(';') if x.strip()]:
                raw.execute(stmt)
            c.end_init(); _PG_READY.add(url)
        return c
    os.makedirs(os.path.dirname(path), exist_ok=True)
    c = sqlite3.connect(path)
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    return c


def init_begin(c):
    if isinstance(c, PGConn): c.begin_init()


def init_end(c):
    if isinstance(c, PGConn): c.end_init()
    else: c.commit()

def audit(c, actor_id, action, target='', ip=''):
    c.execute('INSERT INTO audit_log(at,actor_id,action,target,ip) VALUES(?,?,?,?,?)', (now(), actor_id, action, target, ip))

def log_change(c, actor_id, entity, entity_id, action, detail=''):
    c.execute('INSERT INTO content_change_log(at,actor_id,entity,entity_id,action,detail) VALUES(?,?,?,?,?,?)',
              (now(), actor_id, entity, entity_id, action, detail))
