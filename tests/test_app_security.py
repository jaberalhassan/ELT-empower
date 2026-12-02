import re, pytest
from conftest import login, csrf, onboard


def test_anonymous_is_redirected(app):
    c = app.test_client()
    assert c.get('/dashboard').status_code == 302 and c.get('/analytics').status_code == 302


def test_role_boundaries(app):
    t = login(app, 'teacher2@demo.test'); onboard(app, t)
    assert t.get('/admin/books').status_code == 403 and t.get('/admin/review').status_code == 403 and t.get('/analytics').status_code == 403
    s = login(app, 'supervisor@demo.test')
    assert s.get('/analytics').status_code == 200
    assert s.get('/portfolio').status_code == 403 and s.get('/admin/books').status_code == 403 and s.get('/admin/log').status_code == 403
    tr = login(app, 'trainer@demo.test')
    assert tr.get('/admin/review').status_code == 200 and tr.get('/admin/log').status_code == 403 and tr.get('/analytics').status_code == 403


def test_consent_required_before_dashboard(app):
    app.config['TESTING'] = True
    from core import db
    c = db.connect(app.config['DB_PATH']); c.execute('DELETE FROM teacher_profiles WHERE user_id=(SELECT id FROM users WHERE email=?)', ('teacher3@demo.test',)); c.commit(); c.close()
    t = login(app, 'teacher3@demo.test')
    r = t.get('/dashboard'); assert r.status_code == 302 and '/consent' in r.headers['Location']


def test_post_without_csrf_is_rejected(app):
    t = login(app, 'teacher2@demo.test')
    assert t.post('/assistant', data={'q': 'x'}).status_code == 400


def test_teacher_sees_only_own_reflections(app):
    a = login(app, 'teacher4@demo.test'); onboard(app, a); b = login(app, 'teacher5@demo.test'); onboard(app, b)
    sid = int(re.search(rb'/section/(\d+)', a.get('/library?doc=3').data).group(1))
    a.post(f'/section/{sid}/reflect', data={'_csrf': csrf(a), 'worked': 'سري-خاص-بالمعلم-الرابع', 'change': 'x'})
    assert 'سري-خاص-بالمعلم-الرابع' in a.get('/portfolio').data.decode()
    assert 'سري-خاص-بالمعلم-الرابع' not in b.get('/portfolio').data.decode()
    for e in ('supervisor@demo.test', 'principal1@demo.test', 'admin@demo.test'):
        html = login(app, e).get('/analytics').data.decode()
        assert 'سري-خاص-بالمعلم-الرابع' not in html and 'teacher4' not in html and 'معلم تجريبي 4' not in html


def test_small_school_is_hidden_by_k_threshold(app):
    html = login(app, 'supervisor@demo.test').get('/analytics').data.decode()
    assert html.count('مخفي') >= 1  # demo school 3 has 2 teachers
    from core import db
    c = db.connect(app.config['DB_PATH'])
    small = c.execute("SELECT name FROM organizations WHERE kind='school' AND id=(SELECT org_id FROM users WHERE email='teacher12@demo.test')").fetchone()['name']
    sec = html.split(small)[1].split('<h2')[0]
    assert 'معلمون نشطون' not in sec


def test_teachers_only_see_approved_content(app):
    from core import db
    c = db.connect(app.config['DB_PATH'])
    c.execute("UPDATE chunks SET status='draft'"); c.commit()
    from core import search
    assert search.Index(c).N <= 1  # nothing approved -> nothing retrievable
    c.execute("UPDATE chunks SET status='approved_seed' WHERE quality='ok'"); c.commit()


def test_xss_in_question_is_escaped(app):
    t = login(app, 'teacher2@demo.test')
    r = t.post('/assistant', data={'_csrf': csrf(t), 'q': '<script>alert(1)</script> تصحيح'})
    assert b'<script>alert(1)</script>' not in r.data


def test_drive_import_reports_not_enabled(app):
    a = login(app, 'admin@demo.test')
    r = a.post('/admin/books/ingest', data={'_csrf': csrf(a), 'source': 'drive'}, follow_redirects=True)
    assert r.status_code == 200 and 'غير مفعّل'.encode() in r.data


def test_review_decision_is_logged_and_changes_status(app):
    from core import db
    tr = login(app, 'trainer@demo.test')
    c = db.connect(app.config['DB_PATH']); cid = c.execute("SELECT id FROM chunks WHERE status='approved_seed' LIMIT 1").fetchone()['id']
    tr.post(f'/admin/review/{cid}', data={'_csrf': csrf(tr), 'action': 'approve', 'note': 'ok'})
    row = c.execute('SELECT status, reviewer_id, version FROM chunks WHERE id=?', (cid,)).fetchone()
    assert row['status'] == 'approved' and row['reviewer_id'] and row['version'] == 2
    assert c.execute("SELECT COUNT(*) FROM content_change_log WHERE entity='chunk' AND entity_id=? AND action='approve'", (cid,)).fetchone()[0] == 1


def test_account_deletion_erases_data_and_blocks_login(app):
    t = login(app, 'teacher6@demo.test'); onboard(app, t)
    sid = int(re.search(rb'/section/(\d+)', t.get('/library?doc=3').data).group(1))
    t.post(f'/section/{sid}/reflect', data={'_csrf': csrf(t), 'worked': 'حذف', 'change': ''})
    t.post('/me/delete', data={'_csrf': csrf(t)})
    from core import db
    c = db.connect(app.config['DB_PATH'])
    uid = c.execute("SELECT id FROM users WHERE name='محذوف' AND deleted_at IS NOT NULL").fetchone()['id']
    assert c.execute('SELECT COUNT(*) FROM reflections WHERE user_id=?', (uid,)).fetchone()[0] == 0
    assert login(app, 'teacher6@demo.test').get('/dashboard').status_code == 302
