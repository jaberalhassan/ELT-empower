"""Temporary post-deployment check. Enabled ONLY when ELT_SELFTEST_TOKEN is set; remove the variable afterwards.
GET /__selftest?token=...  drives the app through its own test client against the live database and reports
status codes (no secrets, no personal data). It writes a few rows for the synthetic demo teacher only."""
import os, re, hmac, traceback
from flask import request, jsonify, abort


def register(app):
    @app.route('/__selftest')
    def __selftest():
        tok = os.environ.get('ELT_SELFTEST_TOKEN')
        if not tok or not hmac.compare_digest(request.args.get('token', ''), tok):
            abort(404)
        res = {}
        def run(name, fn):
            try: res[name] = fn()
            except Exception as e: res[name] = 'EXC ' + type(e).__name__ + ': ' + str(e)[:300]
        def login(email):
            c = app.test_client()
            t = re.search(r'name="_csrf" value="([^"]+)"', c.get('/login').get_data(as_text=True)).group(1)
            r = c.post('/login', data={'email': email, 'password': 'demo1234', '_csrf': t})
            return c, r.status_code
        def csrf(c, path):
            return re.search(r'name="_csrf" value="([^"]+)"', c.get(path).get_data(as_text=True)).group(1)
        def sweep(email, paths):
            c, st = login(email); out = {'login': st}
            for p in paths: out[p] = c.get(p).status_code
            return out
        T = ['/my', '/path', '/assess', '/assess/result', '/lab', '/lab/s1', '/lab/s7', '/apply', '/feedback/week', '/feedback/final', '/issue', '/assistant', '/library', '/my/export.json'] + ['/module/m%d' % i for i in range(1, 10)]
        run('teacher_pages', lambda: sweep('teacher1@demo.test', T))
        run('admin_pages', lambda: sweep('admin@demo.test', ['/pilot', '/pilot?demo=1', '/admin/books', '/admin/log', '/admin/users', '/admin/review']))
        run('trainer_pages', lambda: sweep('trainer@demo.test', ['/coach', '/admin/review']))
        run('principal_pages', lambda: sweep('principal1@demo.test', ['/analytics']))
        def writes():
            c, _ = login('teacher12@demo.test'); out = {}
            t = csrf(c, '/lab/s1'); r = c.post('/lab/s1', data={'_csrf': t, 'choice': '0', 'reasoning': 'self-test reasoning text'}); out['lab_post'] = r.status_code
            t = csrf(c, '/apply'); r = c.post('/apply', data={'_csrf': t, 'module': 'm1', 'task': 'self-test task', 'planned_date': '2026-12-10'}); out['apply_post'] = r.status_code
            t = csrf(c, '/issue'); r = c.post('/issue', data={'_csrf': t, 'category': 'Other', 'description': 'self-test issue (synthetic)', 'page': 'selftest'}); out['issue_post'] = r.status_code
            t = csrf(c, '/module/m1'); r = c.post('/module/m1', data={'_csrf': t, 'activity': '0', 'reflection': 'self-test'}); out['module_post'] = r.status_code
            return out
        run('teacher_writes', writes)
        def counts():
            c = app.test_client(); from core import db
            conn = db.connect(app.config['DB_PATH'])
            out = {t: conn.execute('SELECT COUNT(*) n FROM ' + t).fetchone()['n'] for t in ('users', 'chunks', 'ep_profiles', 'ep_sim_attempts', 'ep_applications', 'ep_issues')}
            out['backend'] = type(conn).__name__; conn.close(); return out
        run('counts', counts)
        res['all_ok'] = not any(isinstance(v, str) or (isinstance(v, dict) and any((x not in (200, 302)) for x in v.values() if isinstance(x, int))) for k, v in res.items() if k != 'counts')
        return jsonify(res)
