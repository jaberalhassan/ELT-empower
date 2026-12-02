"""Book processing pipeline: adapter -> clean -> segment -> chunk -> tag -> quality report.

Source adapters
  LocalJsonAdapter  WORKS: reads page-split JSON extracted from the PDFs ({"1": "text", ...}).
  DriveAdapter      NOT ENABLED: needs OAuth credentials + licence approval; raises NotConfigured.
"""
import json, os, re, hashlib
from . import db
from .textutil import clean_page_text, split_sentences
from .taxonomy import STRATEGIES

BOOK_REGISTRY = {
    # filename -> metadata entered by the project team. stage/grade are UNVERIFIED unless the guide states them.
    'We_Can_1_Teacher_Guide.pdf.pages.json': dict(title='We Can! 1 — Teacher\'s Guide', subject='اللغة الإنجليزية',
        stage_label='يُحدَّد عند المراجعة', grade_label='الصف الأول (ورد في أهداف الدليل ص64)'),
    'We_Can_3_Teacher_Guide.pdf.pages.json': dict(title='We Can! 3 — Teacher\'s Guide', subject='اللغة الإنجليزية',
        stage_label='يُحدَّد عند المراجعة', grade_label='يُحدَّد عند المراجعة'),
    'Top_Goal_2_-Teacher_guide_1447.pdf.pages.json': dict(title='Top Goal 2 — Teacher\'s Guide', subject='اللغة الإنجليزية',
        stage_label='يُحدَّد عند المراجعة', grade_label='يُحدَّد عند المراجعة'),
    'Mega_Goal_3_Teacher_Guide.pdf.pages.json': dict(title='Mega Goal 3 — Teacher\'s Guide', subject='اللغة الإنجليزية',
        stage_label='يُحدَّد عند المراجعة', grade_label='يُحدَّد عند المراجعة', segmentation='windows'),
}


class NotConfigured(Exception):
    pass


class LocalJsonAdapter:
    kind = 'local_json'

    def __init__(self, folder):
        self.folder = folder

    def list_books(self):
        return sorted(f for f in (os.listdir(self.folder) if os.path.isdir(self.folder) else []) if f.endswith('.pages.json'))

    def read(self, filename):
        p = os.path.join(self.folder, filename)
        raw = open(p, 'rb').read()
        pages = json.load(open(p, encoding='utf-8'))
        return {int(k): v for k, v in pages.items()}, hashlib.sha256(raw).hexdigest(), p


class DriveAdapter:
    """Placeholder. A real implementation uses the Drive API (read-only scope) with the
    permissions granted by the Institute, then PDF text extraction (+OCR fallback)."""
    kind = 'drive'

    def __init__(self, *a, **k):
        raise NotConfigured('تكامل Google Drive غير مفعّل في النموذج الأولي: يحتاج بيانات اعتماد وموافقة الجهة المالكة للمحتوى.')


_LNAMES = r'(Talk Time|Words|Phonics Practice|Phonics|Finding Out Time|Grammar in Action|Rhythms and Reading|Fun Time|Challenge Time|Reading|Review|Story Time)'
_LESSON = re.compile(r'Lesson\s+(\d+)\s*[•·]\s*' + _LNAMES)
_UNIT = re.compile(r'Unit\s+(\d+)')
_INTRO_RAW = re.compile(r'^\s*Introduction\s+\*\*(.+?)\*\*')
_MG_UNIT = re.compile(r'(?:Teacher.s Guide\s+|^\d+\s+)(\d{1,2})\s+([A-Z][a-z]+(?: [A-Za-z]+){0,3}?)\s+(?:\d+\b|Quick Check|Listen|Vocabulary|Grammar)')


def detect_heading(text, raw=''):
    """Return (unit, label) if the page starts with a recognisable heading, else (None, None)."""
    m = _INTRO_RAW.match(raw[:200]) if raw else None
    if m:
        return None, 'Introduction: ' + re.sub(r'[*\\]', '', m.group(1)).strip()[:48]
    head = text[:220]
    m = _LESSON.search(head)
    if m:
        u = _UNIT.search(head)
        return (f'Unit {u.group(1)}' if u else None), f'Lesson {m.group(1)} • {m.group(2).strip()}'
    m = _MG_UNIT.search(head)
    if m:
        return f'Unit {m.group(1)}', m.group(2).strip()
    return None, None


def chunk_page(text, limit=1100):
    if len(text) <= limit:
        return [text]
    out, cur = [], ''
    for s in split_sentences(text):
        if cur and len(cur) + len(s) > limit:
            out.append(cur.strip()); cur = ''
        cur += s + ' '
    if cur.strip():
        out.append(cur.strip())
    return out


_NOISE = re.compile(r'Shutterstock|Alamy|©|Getty|iStock|Photo Credits|ISBN|All rights reserved|\.indd|WC_\d+_|Scope and Sequence|^Contents\b', re.I)


def chunk_quality(piece):
    """'ok' = prose a teacher can use; 'toc' = contents/credits/index; 'short' = too little text."""
    if len(piece) < 120:
        return 'short'
    digits = sum(ch.isdigit() for ch in piece) / len(piece)
    if digits > 0.09 or _NOISE.search(piece[:300]) or len(_NOISE.findall(piece)) >= 2:
        return 'toc'
    return 'ok'


def tag_chunk(text):
    tags = []
    for key, (_ar, rx, comp) in STRATEGIES.items():
        n = len(re.findall(rx, text, re.I))
        if n:
            tags.append(('strategy', key, min(1.0, 0.4 + 0.15 * n)))
    return tags


def ingest_book(conn, adapter, filename, actor_id=None):
    pages, checksum, ref = adapter.read(filename)
    meta = BOOK_REGISTRY.get(filename, dict(title=filename, subject='غير محدد', stage_label='يُحدَّد عند المراجعة', grade_label='يُحدَّد عند المراجعة'))
    row = conn.execute('SELECT id, checksum, version FROM source_documents WHERE filename=?', (filename,)).fetchone()
    if row and row['checksum'] == checksum:
        return row['id'], 'unchanged'
    if row:  # new version: drop derived rows (history kept in change log)
        doc_id = row['id']; ver = row['version'] + 1
        conn.execute('DELETE FROM chunk_tags WHERE chunk_id IN (SELECT id FROM chunks WHERE doc_id=?)', (doc_id,))
        conn.execute('DELETE FROM chunks WHERE doc_id=?', (doc_id,))
        conn.execute('DELETE FROM sections WHERE doc_id=?', (doc_id,))
        conn.execute('UPDATE source_documents SET checksum=?, version=?, ingested_at=? WHERE id=?', (checksum, ver, db.now(), doc_id))
        action = 're-ingested'
    else:
        cur = conn.execute('INSERT INTO source_documents(title,filename,subject,stage_label,grade_label,source_kind,source_ref,checksum,ingested_at) VALUES(?,?,?,?,?,?,?,?,?)',
                           (meta['title'], filename, meta['subject'], meta['stage_label'], meta['grade_label'], adapter.kind, ref, checksum, db.now()))
        doc_id = cur.lastrowid; action = 'ingested'
    empty = 0; n_chunks = 0
    mode = meta.get('segmentation', 'headings')
    # 1) per-page headings -> runs
    runs = []  # [unit,label,[pages]]
    cur_unit = None; cur_label = None
    for pno in sorted(pages):
        text = clean_page_text(pages[pno])
        if len(text) < 40:
            empty += 1
            continue
        u, lab = (None, None) if mode == 'windows' else detect_heading(text, pages[pno])
        if lab and lab != cur_label:
            cur_unit = u or cur_unit; cur_label = lab
            runs.append([cur_unit, cur_label, []])
        elif not runs:
            cur_label = 'مقدمة وفهارس' if mode != 'windows' else None
            runs.append([None, cur_label, []])
        runs[-1][2].append((pno, text))
    # 2) split long runs into windows so a "lesson" stays small enough to prepare in minutes
    WIN = 4
    sections = []
    for unit, label, plist in runs:
        if len(plist) > 8 or label is None:
            for i in range(0, len(plist), WIN):
                part = plist[i:i + WIN]
                nm = f'الصفحات {part[0][0]}–{part[-1][0]}'  # long runs: heading no longer trustworthy
                sections.append((unit, nm, part))
        else:
            sections.append((unit, label, plist))
    for unit, label, plist in sections:
        cur = conn.execute('INSERT INTO sections(doc_id,label,unit,page_from,page_to) VALUES(?,?,?,?,?)', (doc_id, label, unit, plist[0][0], plist[-1][0]))
        sec_id = cur.lastrowid
        for pno, text in plist:
            for i, piece in enumerate(chunk_page(text)):
                quality = chunk_quality(piece)
                c = conn.execute('INSERT INTO chunks(doc_id,section_id,page,seq,text,n_chars,quality) VALUES(?,?,?,?,?,?,?)',
                                 (doc_id, sec_id, pno, i, piece, len(piece), quality))
                for t, k, conf in tag_chunk(piece):
                    conn.execute('INSERT OR IGNORE INTO chunk_tags VALUES(?,?,?,?,?)', (c.lastrowid, t, k, 'auto', conf))
                n_chunks += 1
    conn.execute('UPDATE source_documents SET pages=?, empty_pages=? WHERE id=?', (len(pages), empty, doc_id))
    db.log_change(conn, actor_id, 'source_document', doc_id, action, f'chunks={n_chunks}, empty_pages={empty}')
    conn.commit()
    return doc_id, action


def seed_approve(conn):
    """DEMO ONLY: marks well-formed chunks 'approved_seed' so the teacher side has content.
    This is NOT human review; the UI shows these as 'اعتماد تجريبي'."""
    conn.execute("UPDATE chunks SET status='approved_seed', review_note='اعتماد تجريبي آلي لأغراض العرض — ليس مراجعة بشرية', reviewed_at=? WHERE status='draft' AND quality='ok' AND n_chars>=200", (db.now(),))
    conn.commit()
