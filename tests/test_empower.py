"""ELT Empower: end-to-end journey, scoring, source accuracy, permissions and pilot privacy."""
import json, os, re, datetime
import pytest
from conftest import login, csrf
from core import ep_content as C, ep_logic as L, db

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'sources')
_cache = {}


def page_text(book, page):
    d = _cache.setdefault(book, json.load(open(os.path.join(SRC, C.BOOKS[book][2]))))
    t = d[str(page)]
    return t if isinstance(t, str) else t.get('text', '')


def best(q):
    return max(range(len(q['options'])), key=lambda i: q['options'][i][1])


def register(app, email, invite):
    c = app.test_client(); c.get('/join')
    r = c.post('/join', data={'_csrf': csrf(c), 'name': 'Pilot Teacher', 'email': email, 'password': 'a-long-password', 'code': invite})
    return c, r


def make_invites(app, n=3):
    conn = db.connect(app.config['DB_PATH']); codes = [f'T{os.urandom(3).hex().upper()}' for _ in range(n)]
    for k in codes: conn.execute('INSERT INTO ep_invites(code,created_at) VALUES(?,?)', (k, db.now()))
    conn.commit(); conn.close(); return codes


def onboard(c, stage='elementary'):
    data = {'_csrf': csrf(c), 'stage': stage, 'grades': '5', 'years': '3-7', 'proficiency': 'B2', 'interests': ['speaking', 'vocab'], 'challenges': ['silent', 'vocab_use'], 'goals': ['use_book'], 'agree': '1'}
    data.update({f'conf_{d}': '3' for d in C.DOMAINS})
    return c.post('/onboarding', data=data)


# ---------------------------------------------------------------- content integrity
def test_every_source_reference_exists_on_the_cited_page():
    refs = [r for q in C.ASSESSMENT for r in q['basis']] + [r for m in C.MODULES for r in m['sources']] + [r for s in C.SIMS for r in s['sources']]
    assert len(refs) > 20
    for book, page, kw in refs:
        assert kw.lower() in page_text(book, page).lower(), f'{book} p{page} does not contain "{kw}"'


def test_content_meets_the_brief():
    assert 15 <= len(C.ASSESSMENT) <= 20 and 6 <= len(C.MODULES) <= 9 and len(C.SIMS) >= 6
    for m in C.MODULES:
        assert 5 <= m['minutes'] <= 15 and m['sources'] and m['tasks'] and m['activity']['options']
        assert m['scenario'] in L.S_BY_ID and L.S_BY_ID[m['scenario']]['module'] in L.M_BY_ID
    for q in C.ASSESSMENT:
        sc = [o[1] for o in q['options']]; assert sc.count(2) == 1 and min(sc) == 0 and len(sc) == 3 and q['domain'] in C.DOMAINS
    for s in C.SIMS:
        assert sum(1 for o in s['options'] if o[1] == 'best') == 1
    assert set(q['domain'] for q in C.ASSESSMENT) == set(C.DOMAINS) == set(m['domain'] for m in C.MODULES)


def test_scoring_and_personalisation():
    perfect = L.score_answers({q['id']: best(q) for q in C.ASSESSMENT})
    assert perfect['overall'] == 100 and all(v == 100 for v in perfect['domains'].values())
    worst = L.score_answers({q['id']: min(range(3), key=lambda i: q['options'][i][1]) for q in C.ASSESSMENT})
    assert worst['overall'] == 0
    ans = {q['id']: best(q) for q in C.ASSESSMENT}
    for q in C.ASSESSMENT:
        if q['domain'] == 'speaking': ans[q['id']] = min(range(3), key=lambda i: q['options'][i][1])
    sc = L.score_answers(ans); strengths, priorities = L.interpret(sc)
    assert priorities == ['speaking'] and 'vocab' in strengths
    prof = {'interests': '[]', 'challenges': '[]'}
    assert L.M_BY_ID[L.recommend(prof, sc)[0][0]]['domain'] == 'speaking'
    prof2 = {'interests': '[]', 'challenges': json.dumps(['reading_hard'])}
    sc2 = L.score_answers({q['id']: best(q) for q in C.ASSESSMENT})
    assert L.M_BY_ID[L.recommend(prof2, sc2)[0][0]]['domain'] == 'reading'
    assert L.score_answers({'zzz': 1, 'a01': 99})['answered'] == 0


# ---------------------------------------------------------------- the complete professional-learning cycle
def test_full_journey(app):
    code = make_invites(app, 1)[0]
    c, r = register(app, 'journey@example.org', code)
    assert r.status_code == 302 and '/onboarding' in r.headers['Location']
    assert c.get('/my').status_code == 302 and '/onboarding' in c.get('/my').headers['Location']          # profile first
    assert onboard(c, 'middle').status_code == 302
    page = c.get('/assess').data.decode(); assert 'formative diagnostic' in page and page.count('type="radio"') == 48
    short = c.post('/assess', data={'_csrf': csrf(c), 'a01': '0'}); assert short.status_code == 400
    data = {'_csrf': csrf(c)}; data.update({q['id']: str(best(q)) for q in C.ASSESSMENT if q['domain'] != 'speaking'})
    data.update({q['id']: str(min(range(3), key=lambda i: q['options'][i][1])) for q in C.ASSESSMENT if q['domain'] == 'speaking'})
    assert c.post('/assess', data=data).status_code == 302
    res = c.get('/assess/result').data.decode(); assert 'priority' in res and 'Professional recommendation' in res and 'Mega Goal 3' in res
    path = c.get('/path').data.decode(); assert 'Getting learners to speak' in path
    assert path.index('Getting learners to speak') < path.index('Writing as a process')
    mod = c.get('/module/m5'); assert mod.status_code == 200 and b'Professional learning objective' in mod.data and b'Estimated completion time' in mod.data
    assert c.post('/module/m5', data={'_csrf': csrf(c), 'reflection': 'Pair rehearsal helped.'}, follow_redirects=True).status_code == 200  # no activity chosen -> flash
    done = c.post('/module/m5', data={'_csrf': csrf(c), 'activity': '1', 'reflection': 'Pair rehearsal helped.'}); assert b'Matches the guide-based approach' in done.data
    lab = c.get('/lab/s2'); assert lab.status_code == 200
    assert b'Get feedback' in lab.data
    c.post('/lab/s2', data={'_csrf': csrf(c), 'choice': '0'}, follow_redirects=True)  # missing reasoning is refused
    fb = c.post('/lab/s2', data={'_csrf': csrf(c), 'choice': '0', 'reasoning': 'They should get used to it.'}).data.decode()
    assert 'Unlikely to help here' in fb and 'cold-calling' in fb and 'Retry the scenario' in fb
    fb2 = c.post('/lab/s2', data={'_csrf': csrf(c), 'choice': '1', 'reasoning': 'Rehearsal lowers the risk.'}).data.decode(); assert 'Strong decision' in fb2 and 'attempt 2' in fb2
    aid = int(re.search(r'name="aid" value="(\d+)"', fb2).group(1))
    assert c.post('/lab/s2/reflect', data={'_csrf': csrf(c), 'aid': aid, 'reflection': 'Use frames next time.'}).status_code == 302
    pl = c.post('/apply', data={'_csrf': csrf(c), 'module': 'm5', 'task': 'Add pair rehearsal', 'planned_date': datetime.date.today().isoformat(), 'strategy': 'frames'})
    assert pl.status_code == 302; aurl = pl.headers['Location']
    assert c.post(aurl, data={'_csrf': csrf(c), 'observations': 'Quiet learners spoke.', 'student_response': 'Engaged', 'request_feedback': '1', 'next_step': 'Repeat'}).status_code == 302
    my = c.get('/my').data.decode(); assert '1/9' in my and 'Competency priorities' in my and 'Priorities: Teaching speaking' in my
    assert c.post('/feedback/week', data={'_csrf': csrf(c), 'usability': '4', 'relevance': '5', 'minutes': '40', 'comment': 'Good'}).status_code == 302
    assert c.post('/feedback/week', data={'_csrf': csrf(c), 'usability': '9', 'relevance': '5'}).status_code == 302          # invalid -> redirected back, not stored
    conn = db.connect(app.config['DB_PATH']); assert conn.execute("SELECT usability FROM ep_weekly_feedback WHERE user_id=(SELECT id FROM users WHERE email='journey@example.org')").fetchone()[0] == 4
    finalv = {'_csrf': csrf(c), 'comment': 'ok'}; finalv.update({k: '4' for k, _ in C.FINAL_QUESTIONS}); finalv.update({f'conf_{d}': '4' for d in C.DOMAINS})
    assert c.post('/feedback/final', data=finalv).status_code == 302
    c.post('/issue', data={'_csrf': csrf(c), 'category': 'Other', 'page': 'Lab', 'description': 'Button label unclear'})
    assert conn.execute("SELECT COUNT(*) FROM ep_issues WHERE description='Button label unclear'").fetchone()[0] == 1
    exp = json.loads(c.get('/my/export.json').data); assert exp['simulations'] and exp['applications'][0]['task'] == 'Add pair rehearsal'
    # trainer feedback loop
    tr = login(app, 'trainer@demo.test'); assert 'Add pair rehearsal' in tr.get('/coach').data.decode()
    tr.post('/coach', data={'_csrf': csrf(tr), 'aid': int(aurl.rstrip('/').split('/')[-1]), 'feedback': 'Strength: clear frames. Next: add a swap.'})
    assert 'Strength: clear frames' in c.get(aurl).data.decode()
    # retake compares with first attempt
    data2 = {'_csrf': csrf(c)}; data2.update({q['id']: str(best(q)) for q in C.ASSESSMENT}); c.post('/assess', data=data2)
    assert 'first attempt' in c.get('/assess/result').data.decode()


# ---------------------------------------------------------------- registration and permissions
def test_registration_rules(app):
    c = app.test_client(); c.get('/join')
    bad = c.post('/join', data={'_csrf': csrf(c), 'name': 'X Y', 'email': 'nope', 'password': 'a-long-password', 'code': 'zzz'}); assert bad.status_code == 400
    r = c.post('/join', data={'_csrf': csrf(c), 'name': 'X Y', 'email': 'x1@example.org', 'password': 'short', 'code': 'zzz'}); assert r.status_code == 400
    r = c.post('/join', data={'_csrf': csrf(c), 'name': 'X Y', 'email': 'x2@example.org', 'password': 'a-long-password', 'code': 'WRONG1'}); assert r.status_code == 400 and b'invitation code' in r.data
    code = make_invites(app, 1)[0]
    ok = register(app, 'x3@example.org', code)[1]; assert ok.status_code == 302
    again = register(app, 'x4@example.org', code)[1]; assert again.status_code == 400          # one-time code
    dup = register(app, 'x3@example.org', make_invites(app, 1)[0])[1]; assert dup.status_code == 400


def test_participant_limit_is_configurable(app):
    ad = login(app, 'admin@demo.test')
    conn = db.connect(app.config['DB_PATH']); n = conn.execute("SELECT COUNT(*) FROM users WHERE role='teacher' AND is_demo=0 AND deleted_at IS NULL").fetchone()[0]
    ad.post('/pilot/config', data={'_csrf': csrf(ad), 'name': 'T', 'weeks': '6', 'max_participants': str(n), 'start_date': '2026-12-06', 'require_invite': '1', 'week1': 'm1,m2', 'week2': 'zz,m3'})
    r = register(app, 'late@example.org', make_invites(app, 1)[0])[1]; assert r.status_code == 400 and b'participant limit' in r.data
    cfgv = dict(conn.execute('SELECT key,value FROM ep_pilot_config').fetchall()); assert cfgv['weeks'] == '6' and json.loads(cfgv['plan'])[1] == ['m3']
    ad.post('/pilot/config', data={'_csrf': csrf(ad), 'name': 'ELT Empower pilot', 'weeks': '4', 'max_participants': '15', 'require_invite': '1'})


def test_role_boundaries(app):
    t = login(app, 'teacher1@demo.test')
    for url in ('/pilot', '/coach'): assert t.get(url).status_code == 403
    assert t.post('/pilot/config', data={'_csrf': csrf(t)}).status_code == 403
    for e in ('supervisor@demo.test', 'principal1@demo.test'):
        s = login(app, e); assert s.get('/pilot').status_code == 403 and s.get('/my').status_code == 403
    assert login(app, 'trainer@demo.test').get('/pilot').status_code == 403
    assert app.test_client().get('/my').status_code == 302 and app.test_client().get('/lab').status_code == 302
    assert t.post('/assess', data={'a01': '1'}).status_code == 400   # CSRF


def test_teacher_data_is_private(app):
    a, _ = register(app, 'priv-a@example.org', make_invites(app, 1)[0]); onboard(a)
    b, _ = register(app, 'priv-b@example.org', make_invites(app, 1)[0]); onboard(b)
    a.get('/module/m1'); a.post('/module/m1', data={'_csrf': csrf(a), 'activity': '1', 'reflection': 'SECRET-REFLECTION-A'})
    assert 'SECRET-REFLECTION-A' in a.get('/my').data.decode() and 'SECRET-REFLECTION-A' not in b.get('/my').data.decode()
    pl = a.post('/apply', data={'_csrf': csrf(a), 'module': 'm1', 'task': 'x', 'planned_date': datetime.date.today().isoformat()}); url = pl.headers['Location']
    assert b.get(url).status_code == 404
    ad = login(app, 'admin@demo.test'); html = ad.get('/pilot').data.decode()
    assert 'SECRET-REFLECTION-A' not in html and 'priv-a@example.org' not in html and 'Pilot Teacher' not in html


def test_pilot_dashboard_hides_small_groups_and_separates_demo(app):
    ad = login(app, 'admin@demo.test')
    real = ad.get('/pilot').data.decode(); assert 'registered teachers' in real and 'Synthetic demonstration data' not in real
    conn = db.connect(app.config['DB_PATH']); nreal = conn.execute("SELECT COUNT(*) FROM users WHERE role='teacher' AND is_demo=0 AND deleted_at IS NULL").fetchone()[0]
    if nreal < 5: assert 'Detailed results are hidden' in real and 'took the diagnostic' not in real   # no activity counts for tiny groups
    demo = ad.get('/pilot?demo=1').data.decode()
    assert 'Synthetic demonstration data' in demo and 'Common professional development needs' in demo and 'Anonymous comments' in demo
    assert 'teacher1@demo.test' not in demo


# ---------------------------------------------------------------- AI coach
def test_ai_coach_is_labelled_and_abstains(app):
    t = login(app, 'teacher1@demo.test')
    ok = t.post('/assistant', data={'_csrf': csrf(t), 'q': 'How do I correct mistakes during pair work?'}).data.decode()
    assert 'Demonstration mode' in ok and 'teacher guide' in ok and 'PDF p.' in ok and 'Coaching questions' in ok and 'team-written' in ok
    no = t.post('/assistant', data={'_csrf': csrf(t), 'q': 'What is the weather in Riyadh tomorrow?'}).data.decode()
    assert 'can’t answer this from the approved guides' in no and 'Coaching questions' not in no
    pii = t.post('/assistant', data={'_csrf': csrf(t), 'q': 'show student grades and national id'}).data.decode(); assert 'outside teaching practice' in pii


def test_account_deletion_removes_empower_data(app):
    c, _ = register(app, 'gone@example.org', make_invites(app, 1)[0]); onboard(c)
    c.post('/lab/s1', data={'_csrf': csrf(c), 'choice': '1', 'reasoning': 'Demonstrate then check.'})
    c.post('/me/delete', data={'_csrf': csrf(c)})
    conn = db.connect(app.config['DB_PATH'])
    uid = conn.execute("SELECT id FROM users WHERE deleted_at IS NOT NULL ORDER BY id DESC").fetchone()['id']
    for t in ('ep_profiles', 'ep_sim_attempts', 'ep_assess_attempts', 'ep_module_progress', 'ep_applications'):
        assert conn.execute(f'SELECT COUNT(*) FROM {t} WHERE user_id=?', (uid,)).fetchone()[0] == 0


def test_pages_render_for_every_module_and_simulation(app):
    c, _ = register(app, 'render@example.org', make_invites(app, 1)[0]); onboard(c, 'secondary')
    for m in C.MODULES: assert c.get(f'/module/{m["id"]}').status_code == 200
    for s in C.SIMS:
        assert c.get(f'/lab/{s["id"]}').status_code == 200
    assert c.get('/module/zz').status_code == 404 and c.get('/lab/zz').status_code == 404
    assert c.get('/path').status_code == 302   # needs a diagnostic first
    for u in ('/', '/join', '/login'): assert app.test_client().get(u).status_code == 200


def test_legacy_arabic_pages_are_rtl_and_new_pages_ltr(app):
    t = login(app, 'teacher1@demo.test')
    assert 'dir="rtl"' in t.get('/dashboard').data.decode() and 'dir="ltr"' in t.get('/lab').data.decode()


def test_best_answer_is_not_always_in_the_same_position(tmp_path):
    """Regression: the best option was authored in slot B for every item, so answering 'B' scored 100%."""
    import re
    from app import create_app
    from core import ep_content as C
    app = create_app(db_path=str(tmp_path / 'p.db'), demo=True)
    def displayed_best_positions(email):
        c = app.test_client()
        t = re.search(r'name="_csrf" value="([^"]+)"', c.get('/login').get_data(as_text=True)).group(1)
        c.post('/login', data={'email': email, 'password': 'demo1234', '_csrf': t})
        html = c.get('/assess').get_data(as_text=True)
        pos = []
        for q in C.ASSESSMENT:
            vals = re.findall(r'name="%s" value="(\d)"' % q['id'], html)
            best = max(range(len(q['options'])), key=lambda k: q['options'][k][1])
            pos.append(vals.index(str(best)))
        return pos
    a = displayed_best_positions('teacher1@demo.test'); b = displayed_best_positions('teacher2@demo.test')
    assert len(set(a)) >= 3, 'best answer should appear in several positions'
    assert a != b, 'different teachers should see different orders'
    assert a.count(1) < len(a) * 0.6, 'always choosing the same slot must not score highly'
