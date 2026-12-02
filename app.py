"""ELT Empower | تمكين — pilot MVP (Flask). Run:  python app.py   then open http://127.0.0.1:5000
Provisional name/identity. Not an official product of the Institute."""
import os, json, secrets, datetime, functools
from flask import Flask, g, request, session, redirect, url_for, render_template, abort, flash, jsonify, Response
from werkzeug.security import check_password_hash
from core import db, pipeline, search, assistant, learning, seed
import empower
from core.taxonomy import STRATEGIES, COMPETENCIES

BASE = os.path.dirname(os.path.abspath(__file__))
WEEKLY_CAP_MIN = 12
K_MIN = 5  # minimum number of teachers before any aggregate is shown


def create_app(db_path=None, sources=None, demo=True):
    app = Flask(__name__)
    app.config['SECRET_KEY'] = os.environ.get('ELT_SECRET') or os.environ.get('DARS_SECRET', 'dev-only-change-me')
    app.config['DB_PATH'] = db_path or os.environ.get('ELT_DB') or os.path.join(BASE, 'data', 'dars.db')
    app.config['SOURCES'] = sources or os.path.join(BASE, 'data', 'sources')
    app.config['DEMO'] = demo
    app.config['SESSION_COOKIE_HTTPONLY'] = True
    app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
    app.config['SESSION_COOKIE_SECURE'] = os.environ.get('ELT_HTTPS') == '1'
    conn = db.connect(app.config['DB_PATH'])
    db.init_begin(conn)  # Postgres: serialise first-run setup across instances
    if not conn.execute('SELECT 1 FROM source_documents LIMIT 1').fetchone():
        ad = pipeline.LocalJsonAdapter(app.config['SOURCES'])
        for f in ad.list_books():
            pipeline.ingest_book(conn, ad, f)
        if demo:
            pipeline.seed_approve(conn)
            seed.seed_demo(conn)
            seed.seed_ep_demo(conn)
    db.init_end(conn)
    conn.close()
    app._index = None

    def get_db():
        if 'db' not in g:
            g.db = db.connect(app.config['DB_PATH'])
        return g.db

    def get_index(refresh=False):
        if app._index is None or refresh:
            app._index = search.Index(get_db())
        return app._index

    @app.teardown_appcontext
    def close_db(_e):
        c = g.pop('db', None)
        if c: c.close()

    @app.before_request
    def load_user():
        g.user = None
        uid = session.get('uid')
        if uid:
            g.user = get_db().execute('SELECT * FROM users WHERE id=? AND deleted_at IS NULL', (uid,)).fetchone()
        if request.method == 'POST' and request.endpoint != 'login':
            if not secrets.compare_digest(request.form.get('_csrf', ''), session.get('csrf', 'x')):
                abort(400, 'رمز الحماية غير صالح')

    @app.context_processor
    def inject():
        if 'csrf' not in session:
            session['csrf'] = secrets.token_hex(16)
        return dict(csrf=session['csrf'], me=g.get('user'), STRATEGIES=STRATEGIES, COMPETENCIES=COMPETENCIES,
                    ROLE_AR={'teacher': 'معلم', 'supervisor': 'مشرف تربوي', 'principal': 'مدير مدرسة', 'trainer': 'مدرب تربوي', 'admin': 'مسؤول المعهد'})

    def roles(*allowed):
        def deco(fn):
            @functools.wraps(fn)
            def w(*a, **k):
                if not g.user:
                    return redirect(url_for('login'))
                if g.user['role'] not in allowed:
                    db.audit(get_db(), g.user['id'], 'denied', request.path, request.remote_addr or ''); get_db().commit()
                    abort(403)
                return fn(*a, **k)
            return w
        return deco

    def week_minutes(uid):
        since = (datetime.datetime.now() - datetime.timedelta(days=7)).isoformat(sep=' ')
        r = get_db().execute('SELECT COALESCE(SUM(minutes),0) m FROM events WHERE user_id=? AND at>=? AND COALESCE(meta,\'\')!=\'synthetic\'', (uid, since)).fetchone()
        return round(r['m'], 1)

    # ---------------- auth ----------------
    @app.route('/', methods=['GET'])
    def landing():
        if g.user:
            return redirect(url_for('home'))
        return render_template('landing.html')

    @app.route('/login', methods=['GET', 'POST'])
    def login():
        if request.method == 'POST':
            u = get_db().execute('SELECT * FROM users WHERE email=? AND deleted_at IS NULL', (request.form.get('email', '').strip().lower(),)).fetchone()
            if u and check_password_hash(u['pw_hash'], request.form.get('password', '')):
                session.clear(); session['uid'] = u['id']; session['csrf'] = secrets.token_hex(16)
                db.audit(get_db(), u['id'], 'login', '', request.remote_addr or ''); get_db().commit()
                return redirect(url_for('home'))
            flash('بيانات الدخول غير صحيحة')
        return render_template('login.html', demo_enabled=app.config['DEMO'])

    @app.route('/logout', methods=['POST'])
    def logout():
        session.clear()
        return redirect(url_for('landing'))

    @app.route('/home')
    def home():
        if not g.user: return redirect(url_for('login'))
        r = g.user['role']
        if r == 'teacher': return redirect(url_for('my'))
        if r in ('supervisor', 'principal'): return redirect(url_for('analytics'))
        return redirect(url_for('admin_books'))

    # ---------------- teacher ----------------
    @app.route('/consent', methods=['GET', 'POST'])
    @roles('teacher')
    def consent():
        c = get_db()
        p = c.execute('SELECT * FROM teacher_profiles WHERE user_id=?', (g.user['id'],)).fetchone()
        if request.method == 'POST':
            if not request.form.get('agree'):
                flash('الموافقة على إشعار الخصوصية مطلوبة للمتابعة'); return redirect(url_for('consent'))
            c.execute('INSERT INTO teacher_profiles(user_id,stage,subject,grade,experience,priority,consent_at) VALUES(?,?,?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET stage=excluded.stage,subject=excluded.subject,grade=excluded.grade,experience=excluded.experience,priority=excluded.priority,consent_at=excluded.consent_at',
                      (g.user['id'], request.form.get('stage'), request.form.get('subject'), request.form.get('grade'), request.form.get('experience'), request.form.get('priority'), db.now()))
            db.audit(c, g.user['id'], 'consent_given', ''); c.commit()
            return redirect(url_for('dashboard'))
        return render_template('consent.html', p=p)

    @app.route('/dashboard')
    @roles('teacher')
    def dashboard():
        c = get_db()
        p = c.execute('SELECT * FROM teacher_profiles WHERE user_id=?', (g.user['id'],)).fetchone()
        if not p or not p['consent_at']:
            return redirect(url_for('consent'))
        prio = {'feedback': 'feedback', 'engagement': 'pairwork', 'differentiation': 'mixed'}.get(p['priority'], 'feedback')
        picks = c.execute("""SELECT s.id, s.label, s.page_from, s.page_to, d.title book, COUNT(*) n FROM chunk_tags t
            JOIN chunks k ON k.id=t.chunk_id JOIN sections s ON s.id=k.section_id JOIN source_documents d ON d.id=s.doc_id
            WHERE t.tag_key=? AND k.status IN ('approved','approved_seed') AND k.quality='ok' GROUP BY s.id, d.title ORDER BY n DESC LIMIT 4""", (prio,)).fetchall()
        recent = c.execute("""SELECT s.id, s.label, s.page_from, s.page_to, d.title book FROM events e JOIN sections s ON s.id=e.section_id JOIN source_documents d ON d.id=s.doc_id
            WHERE e.user_id=? AND COALESCE(e.meta,'')!='synthetic' AND e.kind='section_open' GROUP BY s.id, d.title ORDER BY MAX(e.id) DESC LIMIT 3""", (g.user['id'],)).fetchall()
        last_ref = c.execute('SELECT r.*, s.label FROM reflections r LEFT JOIN sections s ON s.id=r.section_id WHERE r.user_id=? AND r.deleted_at IS NULL ORDER BY r.id DESC LIMIT 1', (g.user['id'],)).fetchone()
        return render_template('dashboard.html', picks=picks, recent=recent, minutes=week_minutes(g.user['id']), cap=WEEKLY_CAP_MIN, last_ref=last_ref, prio_label=STRATEGIES[prio][0])

    @app.route('/library')
    @roles('teacher', 'trainer', 'admin')
    def library():
        c = get_db(); doc = request.args.get('doc', type=int); q = request.args.get('q', '').strip()
        docs = c.execute('SELECT * FROM source_documents ORDER BY id').fetchall()
        results = []
        if q:
            results = get_index().search(q, k=8, doc_id=doc)
            for r in results:
                s = c.execute('SELECT s.label, d.title FROM sections s JOIN source_documents d ON d.id=s.doc_id WHERE s.id=?', (r['section_id'],)).fetchone()
                r['label'], r['book'] = s['label'], s['title']; r['excerpt'] = assistant.ExtractiveComposer().best_sentences(r['text'], set(search.tokenize(q)) | set(search.expand_query(q)[1]))
        secs = []
        if doc:
            secs = c.execute("""SELECT s.*, (SELECT COUNT(*) FROM chunks k WHERE k.section_id=s.id AND k.status IN ('approved','approved_seed') AND k.quality='ok') n_ok FROM sections s WHERE doc_id=? ORDER BY page_from""", (doc,)).fetchall()
        return render_template('library.html', docs=docs, doc=doc, q=q, results=results, secs=secs)

    @app.route('/section/<int:sid>')
    @roles('teacher', 'trainer', 'admin')
    def section(sid):
        c = get_db(); ov = learning.section_overview(c, sid)
        if not ov: abort(404)
        if g.user['role'] == 'teacher':
            c.execute('INSERT INTO events(at,user_id,kind,section_id,minutes) VALUES(?,?,?,?,1.5)', (db.now(), g.user['id'], 'section_open', sid)); c.commit()
        return render_template('section.html', ov=ov)

    @app.route('/section/<int:sid>/rehearse', methods=['GET', 'POST'])
    @roles('teacher')
    def rehearse(sid):
        c = get_db(); ov = learning.section_overview(c, sid)
        if not ov: abort(404)
        if request.method == 'POST':
            choice = request.form.get('choice', type=int); conf = request.form.get('confidence', type=int)
            c.execute('INSERT INTO rehearsals(user_id,section_id,at,confidence,scenario_key,scenario_choice,minutes) VALUES(?,?,?,?,?,?,5)', (g.user['id'], sid, db.now(), conf, ov['scenario_key'], choice))
            c.execute('INSERT INTO events(at,user_id,kind,section_id,minutes) VALUES(?,?,?,?,5)', (db.now(), g.user['id'], 'rehearsal', sid)); c.commit()
            sc = ov['scenario']
            return render_template('rehearse.html', ov=ov, done=True, choice=choice, correct=(choice == sc['best']))
        return render_template('rehearse.html', ov=ov, done=False)

    @app.route('/assistant', methods=['GET', 'POST'])
    @roles('teacher', 'trainer', 'admin')
    def assistant_page():
        res = None; q = request.values.get('q', '').strip()
        if request.method == 'POST' and q:
            res = assistant.answer(get_db(), get_index(), g.user['id'], q)
        return render_template('assistant.html', res=res, q=q)

    @app.route('/section/<int:sid>/reflect', methods=['GET', 'POST'])
    @roles('teacher')
    def reflect(sid):
        c = get_db(); ov = learning.section_overview(c, sid)
        if not ov: abort(404)
        if request.method == 'POST':
            done = {str(i): request.form.get(f'a{i}', 'no') for i in range(len(ov['actions']))}
            c.execute('INSERT INTO reflections(user_id,section_id,at,done_json,worked,change,minutes) VALUES(?,?,?,?,?,?,2)',
                      (g.user['id'], sid, db.now(), json.dumps(done), request.form.get('worked', '')[:600], request.form.get('change', '')[:600]))
            c.execute('INSERT INTO events(at,user_id,kind,section_id,minutes) VALUES(?,?,?,?,2)', (db.now(), g.user['id'], 'reflection', sid)); c.commit()
            flash('حُفظ تأملك في ملف الإنجاز'); return redirect(url_for('portfolio'))
        return render_template('reflect.html', ov=ov)

    @app.route('/portfolio')
    @roles('teacher')
    def portfolio():
        c = get_db()
        refl = c.execute('SELECT r.*, s.label, s.page_from, s.page_to, d.title book FROM reflections r LEFT JOIN sections s ON s.id=r.section_id LEFT JOIN source_documents d ON d.id=s.doc_id WHERE r.user_id=? AND r.deleted_at IS NULL ORDER BY r.id DESC', (g.user['id'],)).fetchall()
        reh = c.execute('SELECT h.*, s.label FROM rehearsals h LEFT JOIN sections s ON s.id=h.section_id WHERE h.user_id=? ORDER BY h.id DESC LIMIT 10', (g.user['id'],)).fetchall()
        return render_template('portfolio.html', refl=refl, reh=reh)

    @app.route('/portfolio/export.json')
    @roles('teacher')
    def export_json():
        c = get_db()
        data = dict(teacher=g.user['name'], exported_at=db.now(),
                    reflections=[dict(r) for r in c.execute('SELECT id,section_id,at,done_json,worked,change,share_level FROM reflections WHERE user_id=? AND deleted_at IS NULL', (g.user['id'],))],
                    rehearsals=[dict(r) for r in c.execute('SELECT section_id,at,confidence,scenario_key,scenario_choice FROM rehearsals WHERE user_id=?', (g.user['id'],))])
        db.audit(c, g.user['id'], 'export_portfolio', ''); c.commit()
        return Response(json.dumps(data, ensure_ascii=False, indent=1), mimetype='application/json', headers={'Content-Disposition': 'attachment; filename=portfolio.json'})

    @app.route('/me/delete', methods=['POST'])
    @roles('teacher')
    def delete_me():
        c = get_db(); uid = g.user['id']
        for t in ('reflections', 'rehearsals', 'ep_profiles', 'ep_assess_attempts', 'ep_module_progress', 'ep_sim_attempts', 'ep_applications', 'ep_weekly_feedback', 'ep_final_eval', 'ep_issues'):
            c.execute(f'DELETE FROM {t} WHERE user_id=?', (uid,))
        c.execute('DELETE FROM events WHERE user_id=?', (uid,))
        c.execute('DELETE FROM citations WHERE conversation_id IN (SELECT id FROM conversations WHERE user_id=?)', (uid,))
        c.execute('DELETE FROM conversations WHERE user_id=?', (uid,))
        c.execute('DELETE FROM teacher_profiles WHERE user_id=?', (uid,))
        c.execute("UPDATE users SET deleted_at=?, name='محذوف', email='deleted-'||id||'@deleted' WHERE id=?", (db.now(), uid))
        db.audit(c, uid, 'delete_account', ''); c.commit(); session.clear()
        return redirect(url_for('landing'))

    # ---------------- analytics (aggregated only) ----------------
    def school_metrics(c, school_id, weeks=4):
        since = (datetime.datetime.now() - datetime.timedelta(weeks=weeks)).isoformat(sep=' ')
        n = c.execute("SELECT COUNT(*) n FROM users WHERE org_id=? AND role='teacher' AND deleted_at IS NULL", (school_id,)).fetchone()['n']
        if n < K_MIN:
            return dict(school_id=school_id, hidden=True, n=n)
        ev = c.execute("""SELECT e.kind, COUNT(*) n, COUNT(DISTINCT e.user_id) u, SUM(e.minutes) m FROM events e JOIN users u ON u.id=e.user_id
            WHERE u.org_id=? AND e.at>=? GROUP BY e.kind""", (school_id, since)).fetchall()
        k = {r['kind']: r for r in ev}
        active = c.execute("SELECT COUNT(DISTINCT e.user_id) u FROM events e JOIN users u ON u.id=e.user_id WHERE u.org_id=? AND e.at>=?", (school_id, since)).fetchone()['u']
        mins = sum((r['m'] or 0) for r in ev)
        top = c.execute("""SELECT t.tag_key, COUNT(*) n FROM events e JOIN users u ON u.id=e.user_id JOIN chunks ck ON ck.section_id=e.section_id
            JOIN chunk_tags t ON t.chunk_id=ck.id AND t.tag_type='strategy' WHERE u.org_id=? AND e.at>=? AND e.kind='section_open' GROUP BY t.tag_key ORDER BY n DESC LIMIT 3""", (school_id, since)).fetchall()
        g_ = lambda kind: (k[kind]['n'] if kind in k else 0)
        return dict(school_id=school_id, hidden=False, n=n, active=active, minutes_per_active_week=round(mins / max(active, 1) / weeks, 1),
                    opens=g_('section_open'), rehearsals=g_('rehearsal'), reflections=g_('reflection'),
                    answers=g_('assistant_answer'), abstains=g_('assistant_abstain'), top=[STRATEGIES[t['tag_key']][0] for t in top if t['tag_key'] in STRATEGIES])

    @app.route('/analytics')
    @roles('supervisor', 'principal', 'admin')
    def analytics():
        c = get_db(); u = g.user
        if u['role'] == 'principal':
            schools = c.execute('SELECT * FROM organizations WHERE id=?', (u['org_id'],)).fetchall()
        else:
            schools = c.execute("SELECT * FROM organizations WHERE kind='school' ORDER BY id").fetchall()
        rows = [(s, school_metrics(c, s['id'])) for s in schools]
        demo = any(s['is_demo'] for s in schools)
        db.audit(c, u['id'], 'view_analytics', ''); c.commit()
        content = c.execute("SELECT status, COUNT(*) n FROM chunks GROUP BY status").fetchall() if u['role'] == 'admin' else []
        return render_template('analytics.html', rows=rows, demo=demo, K=K_MIN, content=content)

    # ---------------- admin / trainer ----------------
    @app.route('/admin/books')
    @roles('admin', 'trainer')
    def admin_books():
        c = get_db()
        docs = c.execute("""SELECT d.*, (SELECT COUNT(*) FROM chunks k WHERE k.doc_id=d.id) n_chunks,
            (SELECT COUNT(*) FROM chunks k WHERE k.doc_id=d.id AND k.status='approved') n_h,
            (SELECT COUNT(*) FROM chunks k WHERE k.doc_id=d.id AND k.status='approved_seed') n_s,
            (SELECT COUNT(*) FROM chunks k WHERE k.doc_id=d.id AND k.status='draft') n_d,
            (SELECT COUNT(*) FROM chunks k WHERE k.doc_id=d.id AND k.quality!='ok') n_bad FROM source_documents d ORDER BY id""").fetchall()
        return render_template('admin_books.html', docs=docs, drive_msg=None)

    @app.route('/admin/books/ingest', methods=['POST'])
    @roles('admin', 'trainer')
    def admin_ingest():
        c = get_db(); src = request.form.get('source', 'local')
        if src == 'drive':
            try:
                pipeline.DriveAdapter()
            except pipeline.NotConfigured as e:
                flash(str(e)); return redirect(url_for('admin_books'))
        ad = pipeline.LocalJsonAdapter(app.config['SOURCES']); out = []
        for f in ad.list_books():
            _id, act = pipeline.ingest_book(c, ad, f, g.user['id']); out.append(act)
        db.audit(c, g.user['id'], 'run_pipeline', ','.join(out)); c.commit(); get_index(True)
        flash('اكتملت المعالجة: ' + '، '.join({'unchanged': 'دون تغيير', 'ingested': 'مستورد', 're-ingested': 'إصدار جديد'}[o] for o in out))
        return redirect(url_for('admin_books'))

    @app.route('/admin/books/<int:did>/license', methods=['POST'])
    @roles('admin')
    def admin_license(did):
        c = get_db(); v = request.form.get('license_status', '')[:80]
        c.execute('UPDATE source_documents SET license_status=? WHERE id=?', (v, did)); db.log_change(c, g.user['id'], 'source_document', did, 'license', v); c.commit()
        return redirect(url_for('admin_books'))

    @app.route('/admin/review')
    @roles('admin', 'trainer')
    def admin_review():
        c = get_db(); doc = request.args.get('doc', type=int); st = request.args.get('status', 'approved_seed'); page = request.args.get('page', 1, type=int)
        cond, args = ['1=1'], []
        if doc: cond.append('k.doc_id=?'); args.append(doc)
        if st != 'all': cond.append('k.status=?'); args.append(st)
        rows = c.execute(f"SELECT k.*, d.title book, s.label FROM chunks k JOIN source_documents d ON d.id=k.doc_id JOIN sections s ON s.id=k.section_id WHERE {' AND '.join(cond)} ORDER BY k.doc_id,k.page,k.seq LIMIT 25 OFFSET ?", args + [(page - 1) * 25]).fetchall()
        tags = {r['id']: [STRATEGIES[t['tag_key']][0] for t in c.execute("SELECT tag_key FROM chunk_tags WHERE chunk_id=? AND tag_type='strategy'", (r['id'],)) if t['tag_key'] in STRATEGIES] for r in rows}
        docs = c.execute('SELECT id,title FROM source_documents').fetchall()
        return render_template('admin_review.html', rows=rows, tags=tags, docs=docs, doc=doc, st=st, page=page)

    @app.route('/admin/review/<int:cid>', methods=['POST'])
    @roles('admin', 'trainer')
    def admin_decide(cid):
        c = get_db(); act = request.form.get('action'); note = request.form.get('note', '')[:300]
        if act not in ('approve', 'reject'): abort(400)
        new = 'approved' if act == 'approve' else 'rejected'
        ch = c.execute('SELECT version FROM chunks WHERE id=?', (cid,)).fetchone()
        if not ch: abort(404)
        c.execute('UPDATE chunks SET status=?, reviewer_id=?, reviewed_at=?, review_note=?, version=version+1 WHERE id=?', (new, g.user['id'], db.now(), note, cid))
        db.log_change(c, g.user['id'], 'chunk', cid, act, note); c.commit(); get_index(True)
        return redirect(request.referrer or url_for('admin_review'))

    @app.route('/admin/log')
    @roles('admin')
    def admin_log():
        c = get_db()
        return render_template('admin_log.html', changes=c.execute('SELECT l.*, u.name actor FROM content_change_log l LEFT JOIN users u ON u.id=l.actor_id ORDER BY l.id DESC LIMIT 60').fetchall(),
                               audits=c.execute('SELECT a.*, u.name actor FROM audit_log a LEFT JOIN users u ON u.id=a.actor_id ORDER BY a.id DESC LIMIT 60').fetchall())

    @app.route('/admin/users')
    @roles('admin')
    def admin_users():
        us = get_db().execute('SELECT u.id,u.name,u.email,u.role,o.name org,u.is_demo FROM users u LEFT JOIN organizations o ON o.id=u.org_id WHERE u.deleted_at IS NULL ORDER BY u.id').fetchall()
        return render_template('admin_users.html', us=us)

    empower.register(app, get_db, roles, K_MIN=K_MIN)
    import selftest; selftest.register(app)

    @app.errorhandler(403)
    def forbidden(_e):
        return render_template('error.html', msg='ليست لديك صلاحية الوصول إلى هذه الصفحة.'), 403

    return app


if __name__ == '__main__':
    create_app(demo=os.environ.get('ELT_DEMO', '1') == '1').run(host=os.environ.get('HOST', '127.0.0.1'), debug=False, port=int(os.environ.get('PORT', 5000)))
