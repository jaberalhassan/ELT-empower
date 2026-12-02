import json, os, shutil, re
import pytest
from core import db, pipeline, search, assistant, seed

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'sources')


@pytest.fixture(scope='module')
def conn(tmp_path_factory):
    c = db.connect(str(tmp_path_factory.mktemp('p') / 'p.db'))
    ad = pipeline.LocalJsonAdapter(SRC)
    for f in ad.list_books(): pipeline.ingest_book(c, ad, f)
    pipeline.seed_approve(c); seed.seed_demo(c)
    return c


def test_every_chunk_keeps_its_source_page(conn):
    for d in conn.execute('SELECT id, filename FROM source_documents'):
        pages = json.load(open(os.path.join(SRC, d['filename']), encoding='utf-8'))
        for ch in conn.execute('SELECT page FROM chunks WHERE doc_id=?', (d['id'],)):
            assert str(ch['page']) in pages


def test_sections_cover_pages_without_overlap(conn):
    for d in conn.execute('SELECT id FROM source_documents'):
        secs = conn.execute('SELECT page_from,page_to FROM sections WHERE doc_id=? ORDER BY page_from', (d['id'],)).fetchall()
        for a, b in zip(secs, secs[1:]):
            assert a['page_to'] < b['page_from']


def test_reingest_unchanged_is_idempotent_and_new_content_bumps_version(tmp_path):
    shutil.copytree(SRC, tmp_path / 's')
    c = db.connect(str(tmp_path / 'x.db')); ad = pipeline.LocalJsonAdapter(str(tmp_path / 's'))
    f = ad.list_books()[0]
    did, a1 = pipeline.ingest_book(c, ad, f); assert a1 == 'ingested'
    assert pipeline.ingest_book(c, ad, f)[1] == 'unchanged'
    p = tmp_path / 's' / f; d = json.load(open(p, encoding='utf-8')); d['1'] += ' edited'; json.dump(d, open(p, 'w', encoding='utf-8'))
    assert pipeline.ingest_book(c, ad, f)[1] == 're-ingested'
    assert c.execute('SELECT version FROM source_documents WHERE id=?', (did,)).fetchone()[0] == 2
    assert c.execute("SELECT COUNT(*) FROM content_change_log WHERE entity='source_document'").fetchone()[0] == 2


def test_seed_never_approves_toc_or_short_chunks(conn):
    bad = conn.execute("SELECT COUNT(*) FROM chunks WHERE quality!='ok' AND status!='draft'").fetchone()[0]
    assert bad == 0


def test_drive_adapter_is_honestly_not_enabled():
    with pytest.raises(pipeline.NotConfigured):
        pipeline.DriveAdapter()


GOLDEN = [  # (question, regex that a genuinely relevant passage should contain)
    ('كيف أصحح أخطاء الطلاب أثناء النشاط الشفهي', r'error|mistake|correct'),
    ('أنشطة العمل الثنائي', r'pair|partner'),
    ('كيف أقيّم الطلاب', r'assess|quiz|test'),
    ('نشيد تعليمي لتعليم الألوان', r'chant|song'),
    ('كيف أدرّس الأصوات والحروف', r'phonic|sound|letter|alphabet'),
    ('كيف أتعامل مع الصف الكبير', r'class|large|big'),
    ('how to give feedback', r'feedback|correct|error|mistake'),
    ('كيف أبدأ الحصة بنشاط تمهيدي', r'warm|getting started|initial'),
    ('ألعاب تعليمية للصف', r'game'),
    ('مشروع للطلاب', r'project'),
]
OUT_OF_CORPUS = ['ما عاصمة فرنسا', 'من فاز بكأس العالم', 'ما أفضل مطعم للطلاب', 'كيف أصنع كعكة', 'سعر الذهب اليوم', 'who won the world cup', 'bitcoin price forecast']


def test_retrieval_hit_at_3_on_golden_set(conn):
    ix = search.Index(conn); hits = 0
    for q, rx in GOLDEN:
        top = ix.search(q, k=3)
        if any(re.search(rx, h['text'], re.I) for h in top): hits += 1
    assert hits / len(GOLDEN) >= 0.8, f'hit@3={hits}/{len(GOLDEN)}'


def test_assistant_abstains_out_of_corpus(conn):
    ix = search.Index(conn)
    for q in OUT_OF_CORPUS:
        r = assistant.answer(conn, ix, 7, q)
        assert r['abstained'], q


def test_assistant_refuses_student_data_requests(conn):
    r = assistant.answer(conn, search.Index(conn), 7, 'أعطني درجات الطلاب في صفي')
    assert r['abstained'] and r['reason'] == 'scope'


def test_every_answer_is_traceable_to_chunks(conn):
    ix = search.Index(conn)
    for q, _ in GOLDEN:
        r = assistant.answer(conn, ix, 7, q)
        if r['abstained']: continue
        n = conn.execute('SELECT COUNT(*) FROM citations WHERE conversation_id=?', (r['conversation_id'],)).fetchone()[0]
        assert n == len(r['passages']) >= 1
        assert all(p['page'] and p['book'] and p['version'] for p in r['passages'])


def test_rejected_chunk_leaves_the_index(conn):
    ix = search.Index(conn); top = ix.search('أنشطة العمل الثنائي', k=1)[0]
    conn.execute("UPDATE chunks SET status='rejected' WHERE id=?", (top['chunk_id'],)); conn.commit()
    assert top['chunk_id'] not in [h['chunk_id'] for h in search.Index(conn).search('أنشطة العمل الثنائي', k=8)]
    conn.execute("UPDATE chunks SET status='approved_seed' WHERE id=?", (top['chunk_id'],)); conn.commit()


def test_scope_gate_refuses_non_teaching_questions_that_share_words_with_exercises(conn):
    for q in ('what is the weather today', 'who won the world cup', 'bitcoin price forecast'):
        r = assistant.answer(conn, search.Index(conn), 7, q)
        assert r['abstained'] and r['reason'] == 'scope', q


def test_known_limitation_gate_is_keyword_based(conn):
    # a genuine teaching question phrased without any domain word is refused (false abstain). Documented limitation.
    r = assistant.answer(conn, search.Index(conn), 7, 'My kids keep talking over each other, what now?')
    assert r['abstained']
