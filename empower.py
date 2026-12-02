"""ELT Empower routes: Profile, Assess, Path, Lab, Practice & Reflect, Insights, Pilot mode.
Registered from app.create_app(); shares its DB helpers, role decorator and CSRF check."""
import json, re, secrets, datetime
from flask import g, request, session, redirect, url_for, render_template, abort, flash, Response
from werkzeug.security import generate_password_hash
from core import db, ep_content as C, ep_logic as L

EMAIL_RX = re.compile(r'^[^@\s]{1,64}@[^@\s]{1,120}\.[^@\s]{2,}$')


def _json(v, allowed=None, limit=20):
    out = [x for x in v if (allowed is None or x in allowed)][:limit]
    return json.dumps(out)


def register(app, get_db, roles, week_cap=None, K_MIN=5):
    import random as _random
    def shuffled(opts, key):
        """Per-teacher, stable display order (form value stays the original index) so the best answer is not always in the same slot."""
        rnd = _random.Random(f"{g.user['id'] if getattr(g, 'user', None) else 0}:{key}")
        idx = list(range(len(opts))); rnd.shuffle(idx)
        return [(i, opts[i]) for i in idx]
    app.jinja_env.globals['shuffled'] = shuffled
    def cfg():
        c = get_db(); d = dict(C.PILOT_DEFAULTS)
        for r in c.execute('SELECT key,value FROM ep_pilot_config'): d[r['key']] = r['value']
        return d

    def profile(uid=None):
        return get_db().execute('SELECT * FROM ep_profiles WHERE user_id=?', (uid or g.user['id'],)).fetchone()

    def need_profile(fn):
        import functools
        @functools.wraps(fn)
        def w(*a, **k):
            if not profile() or not profile()['consent_at']:
                return redirect(url_for('onboarding'))
            return fn(*a, **k)
        return w

    def latest_scores(uid):
        r = get_db().execute('SELECT * FROM ep_assess_attempts WHERE user_id=? ORDER BY attempt_no DESC LIMIT 1', (uid,)).fetchone()
        return (r, json.loads(r['scores_json'])) if r else (None, None)

    def ev(uid, kind, minutes=0, meta=''):
        get_db().execute('INSERT INTO events(at,user_id,kind,minutes,meta) VALUES(?,?,?,?,?)', (db.now(), uid, kind, minutes, meta))

    @app.context_processor
    def ep_inject():
        return dict(EP=C, DOMAINS=C.DOMAINS, bi_stage={k: (e, a) for k, e, a in C.STAGES})

    # ------------------------------------------------------------ registration (invite) and onboarding
    @app.route('/join', methods=['GET', 'POST'])
    def join():
        conf = cfg()
        if request.method == 'POST':
            c = get_db(); f = request.form
            email = f.get('email', '').strip().lower(); name = f.get('name', '').strip(); pw = f.get('password', ''); code = f.get('code', '').strip().upper()
            err = None
            if not EMAIL_RX.match(email): err = 'Enter a valid email address.'
            elif not (2 <= len(name) <= 80): err = 'Enter your name (2–80 characters).'
            elif len(pw) < 10: err = 'Use a password of at least 10 characters.'
            elif c.execute('SELECT 1 FROM users WHERE email=?', (email,)).fetchone(): err = 'This email is already registered.'
            else:
                n = c.execute("SELECT COUNT(*) n FROM users WHERE role='teacher' AND is_demo=0 AND deleted_at IS NULL").fetchone()['n']
                if n >= int(conf['max_participants']): err = 'The pilot has reached its participant limit.'
                inv = c.execute('SELECT * FROM ep_invites WHERE code=? AND used_by IS NULL', (code,)).fetchone()
                if conf['require_invite'] == '1' and not inv: err = err or 'This invitation code is not valid or has been used.'
            if err:
                flash(err); return render_template('join.html', conf=conf, form=f), 400
            org = c.execute("SELECT id FROM organizations WHERE name=? AND is_demo=0", ('ELT Empower pilot',)).fetchone()
            oid = org['id'] if org else c.execute("INSERT INTO organizations(name,kind,is_demo) VALUES('ELT Empower pilot','school',0)").lastrowid
            uid = c.execute('INSERT INTO users(email,name,pw_hash,role,org_id,is_demo,created_at) VALUES(?,?,?,?,?,0,?)', (email, name, generate_password_hash(pw), 'teacher', oid, db.now())).lastrowid
            if inv: c.execute('UPDATE ep_invites SET used_by=?, used_at=? WHERE code=?', (uid, db.now(), code))
            db.audit(c, uid, 'register', '', request.remote_addr or ''); c.commit()
            session.clear(); session['uid'] = uid; session['csrf'] = secrets.token_hex(16)
            return redirect(url_for('onboarding'))
        return render_template('join.html', conf=conf, form={})

    @app.route('/onboarding', methods=['GET', 'POST'])
    @roles('teacher')
    def onboarding():
        c = get_db(); p = profile()
        if request.method == 'POST':
            f = request.form
            if not f.get('agree'):
                flash('Please confirm the privacy notice to continue.'); return redirect(url_for('onboarding'))
            stage = f.get('stage'); years = f.get('years'); prof = f.get('proficiency')
            if stage not in {k for k, _e, _a in C.STAGES} or years not in {k for k, _ in C.EXPERIENCE} or prof not in {k for k, _ in C.PROFICIENCY}:
                flash('Please complete stage, experience and English proficiency.'); return redirect(url_for('onboarding'))
            conf = {}
            for d in C.DOMAINS:
                try: conf[d] = min(5, max(1, int(f.get('conf_' + d, '3'))))
                except ValueError: conf[d] = 3
            vals = (stage, f.get('grades', '')[:40], years, prof, _json(f.getlist('interests'), {k for k, _ in C.INTERESTS}), _json(f.getlist('challenges'), {k for k, _ in C.CHALLENGES}),
                    _json(f.getlist('goals'), {k for k, _ in C.GOALS}), json.dumps(conf))
            c.execute('''INSERT INTO ep_profiles(user_id,stage,grades,years,proficiency,interests,challenges,goals,baseline_conf,consent_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)
              ON CONFLICT(user_id) DO UPDATE SET stage=excluded.stage,grades=excluded.grades,years=excluded.years,proficiency=excluded.proficiency,interests=excluded.interests,
              challenges=excluded.challenges,goals=excluded.goals,baseline_conf=COALESCE(ep_profiles.baseline_conf,excluded.baseline_conf),consent_at=excluded.consent_at,updated_at=excluded.updated_at''',
                      (g.user['id'],) + vals + (db.now(), db.now()))
            db.audit(c, g.user['id'], 'profile_saved', ''); c.commit()
            return redirect(url_for('assess') if not latest_scores(g.user['id'])[0] else url_for('my'))
        sel = lambda k: set(json.loads(p[k] or '[]')) if p else set()
        return render_template('onboarding.html', p=p, interests=sel('interests'), challenges=sel('challenges'), goals=sel('goals'),
                               baseline=json.loads(p['baseline_conf']) if p and p['baseline_conf'] else {})

    # ------------------------------------------------------------ assess
    @app.route('/assess', methods=['GET', 'POST'])
    @roles('teacher')
    @need_profile
    def assess():
        c = get_db(); prev, _s = latest_scores(g.user['id'])
        if request.method == 'POST':
            answers = {}
            for q in C.ASSESSMENT:
                v = request.form.get(q['id'], type=int)
                if v is not None and 0 <= v < len(q['options']): answers[q['id']] = v
            if len(answers) < len(C.ASSESSMENT):
                flash(f'Please answer all {len(C.ASSESSMENT)} scenarios ({len(C.ASSESSMENT) - len(answers)} left).')
                return render_template('assess.html', prev=prev, form={k: str(v) for k, v in answers.items()}), 400
            sc = L.score_answers(answers); no = (prev['attempt_no'] + 1) if prev else 1
            c.execute('INSERT INTO ep_assess_attempts(user_id,attempt_no,at,answers_json,scores_json) VALUES(?,?,?,?,?)', (g.user['id'], no, db.now(), json.dumps(answers), json.dumps(sc)))
            ev(g.user['id'], 'assessment', 15); c.commit()
            return redirect(url_for('assess_result'))
        return render_template('assess.html', prev=prev, form={})

    @app.route('/assess/result')
    @roles('teacher')
    @need_profile
    def assess_result():
        att, sc = latest_scores(g.user['id'])
        if not att: return redirect(url_for('assess'))
        answers = json.loads(att['answers_json']); strengths, priorities = L.interpret(sc)
        first = get_db().execute('SELECT scores_json FROM ep_assess_attempts WHERE user_id=? ORDER BY attempt_no LIMIT 1', (g.user['id'],)).fetchone()
        base = json.loads(first['scores_json']) if first and att['attempt_no'] > 1 else None
        review = []
        for q in C.ASSESSMENT:
            i = answers.get(q['id'])
            best = max(range(len(q['options'])), key=lambda k: q['options'][k][1])
            review.append(dict(q=q, chosen=i, best=best))
        recs = L.recommend(profile(), sc, 4)
        return render_template('assess_result.html', sc=sc, strengths=strengths, priorities=priorities, review=review, att=att, base=base, recs=recs, M=L.M_BY_ID)

    # ------------------------------------------------------------ path and modules
    def progress(uid):
        return {r['module_id']: r for r in get_db().execute('SELECT * FROM ep_module_progress WHERE user_id=?', (uid,))}

    @app.route('/path')
    @roles('teacher')
    @need_profile
    def path():
        _a, sc = latest_scores(g.user['id']); conf = cfg()
        if not sc: flash('Take the diagnostic first so your pathway can be personalised.'); return redirect(url_for('assess'))
        recs = L.recommend(profile(), sc); done = progress(g.user['id'])
        plan = L.weekly_plan(conf); wk = L.current_week(conf, datetime.date.today())
        return render_template('path.html', recs=recs, M=L.M_BY_ID, done=done, sc=sc, plan=plan, week=wk, conf=conf, sims=L.S_BY_ID)

    @app.route('/module/<mid>', methods=['GET', 'POST'])
    @roles('teacher')
    @need_profile
    def module(mid):
        m = L.M_BY_ID.get(mid) or abort(404); c = get_db(); uid = g.user['id']
        row = progress(uid).get(mid)
        if not row:
            c.execute('INSERT INTO ep_module_progress(user_id,module_id,started_at) VALUES(?,?,?)', (uid, mid, db.now())); ev(uid, 'module_open', 1, mid); c.commit(); row = progress(uid)[mid]
        result = None
        if request.method == 'POST':
            ch = request.form.get('activity', type=int); refl = request.form.get('reflection', '').strip()[:800]
            if ch is None or not (0 <= ch < len(m['activity']['options'])):
                flash('Choose an answer to the activity first.'); return redirect(url_for('module', mid=mid))
            ok = int(ch == m['activity']['correct'])
            c.execute('UPDATE ep_module_progress SET activity_choice=?, activity_correct=?, reflection=?, completed_at=COALESCE(completed_at,?), minutes=? WHERE user_id=? AND module_id=?', (ch, ok, refl, db.now(), m['minutes'], uid, mid))
            ev(uid, 'module_complete', m['minutes'], mid); c.commit(); row = progress(uid)[mid]; result = dict(choice=ch, ok=bool(ok))
        elif row['activity_choice'] is not None:
            result = dict(choice=row['activity_choice'], ok=bool(row['activity_correct']))
        return render_template('module.html', m=m, row=row, result=result, sim=L.S_BY_ID.get(m['scenario']))

    # ------------------------------------------------------------ lab (simulations)
    @app.route('/lab')
    @roles('teacher')
    @need_profile
    def lab():
        rows = get_db().execute('SELECT sim_id, COUNT(*) n, MAX(score) best FROM ep_sim_attempts WHERE user_id=? GROUP BY sim_id', (g.user['id'],)).fetchall()
        return render_template('lab_list.html', done={r['sim_id']: r for r in rows})

    @app.route('/lab/<sid>', methods=['GET', 'POST'])
    @roles('teacher')
    @need_profile
    def lab_sim(sid):
        s = L.S_BY_ID.get(sid) or abort(404); c = get_db(); uid = g.user['id']; res = None
        if request.method == 'POST':
            ch = request.form.get('choice', type=int); why = request.form.get('reasoning', '').strip()[:800]
            if ch is None or not (0 <= ch < len(s['options'])): flash('Choose one decision.'); return redirect(url_for('lab_sim', sid=sid))
            if len(why) < 10: flash('Briefly explain your reasoning (at least a short sentence) before you see feedback.'); return redirect(url_for('lab_sim', sid=sid))
            n = c.execute('SELECT COUNT(*) n FROM ep_sim_attempts WHERE user_id=? AND sim_id=?', (uid, sid)).fetchone()['n'] + 1
            sc = L.sim_score(s, ch)
            aid = c.execute('INSERT INTO ep_sim_attempts(user_id,sim_id,attempt_no,at,choice,reasoning,score) VALUES(?,?,?,?,?,?,?)', (uid, sid, n, db.now(), ch, why, sc)).lastrowid
            ev(uid, 'simulation', 6, sid); c.commit()
            res = dict(choice=ch, reasoning=why, attempt=n, aid=aid, verdict=s['options'][ch][1])
        return render_template('lab.html', s=s, res=res)

    @app.route('/lab/<sid>/reflect', methods=['POST'])
    @roles('teacher')
    @need_profile
    def lab_reflect(sid):
        c = get_db(); aid = request.form.get('aid', type=int)
        c.execute('UPDATE ep_sim_attempts SET reflection=? WHERE id=? AND user_id=? AND sim_id=?', (request.form.get('reflection', '')[:600], aid, g.user['id'], sid)); c.commit()
        flash('Reflection saved.'); return redirect(url_for('lab'))

    # ------------------------------------------------------------ practice & reflect (classroom application)
    @app.route('/apply', methods=['GET', 'POST'])
    @roles('teacher')
    @need_profile
    def apply_list():
        c = get_db(); uid = g.user['id']
        if request.method == 'POST':
            mid = request.form.get('module'); task = request.form.get('task', '').strip()[:300]; dt = request.form.get('planned_date', '')
            m = L.M_BY_ID.get(mid)
            try: datetime.date.fromisoformat(dt)
            except ValueError: dt = ''
            if not m or not task or not dt:
                flash('Choose a module, a task and a planned date.'); return redirect(url_for('apply_list'))
            aid = c.execute('INSERT INTO ep_applications(user_id,module_id,task,planned_date,strategy,created_at) VALUES(?,?,?,?,?,?)', (uid, mid, task, dt, request.form.get('strategy', '')[:300], db.now())).lastrowid
            ev(uid, 'application_planned', 3, mid); c.commit(); flash('Classroom task planned. Come back after the lesson to record what happened.')
            return redirect(url_for('apply_detail', aid=aid))
        rows = c.execute('SELECT * FROM ep_applications WHERE user_id=? ORDER BY id DESC', (uid,)).fetchall()
        done = [mid for mid, r in progress(uid).items() if r['completed_at']]
        return render_template('apply_list.html', rows=rows, done=done, M=L.M_BY_ID, today=datetime.date.today().isoformat())

    @app.route('/apply/<int:aid>', methods=['GET', 'POST'])
    @roles('teacher')
    @need_profile
    def apply_detail(aid):
        c = get_db(); r = c.execute('SELECT * FROM ep_applications WHERE id=? AND user_id=?', (aid, g.user['id'])).fetchone() or abort(404)
        if request.method == 'POST':
            f = request.form
            c.execute('UPDATE ep_applications SET status=?, observations=?, student_response=?, challenges=?, request_feedback=?, next_step=?, done_at=COALESCE(done_at,?) WHERE id=?',
                      ('done', f.get('observations', '')[:800], f.get('student_response', '')[:800], f.get('challenges', '')[:600], 1 if f.get('request_feedback') else 0, f.get('next_step', '')[:400], db.now(), aid))
            ev(g.user['id'], 'application_done', 5, r['module_id']); c.commit(); flash('Saved to your portfolio.'); return redirect(url_for('apply_detail', aid=aid))
        return render_template('apply_detail.html', r=r, m=L.M_BY_ID.get(r['module_id']))

    # ------------------------------------------------------------ teacher insights (own data only)
    @app.route('/my')
    @roles('teacher')
    @need_profile
    def my():
        c = get_db(); uid = g.user['id']; att, sc = latest_scores(uid); pr = progress(uid)
        sims = c.execute('SELECT sim_id, COUNT(*) n, MAX(score) best, MIN(score) first_min FROM ep_sim_attempts WHERE user_id=? GROUP BY sim_id', (uid,)).fetchall()
        apps = c.execute('SELECT * FROM ep_applications WHERE user_id=? ORDER BY id DESC', (uid,)).fetchall()
        recs = L.recommend(profile(), sc, 3) if sc else []
        strengths, priorities = L.interpret(sc) if sc else ([], [])
        nxt = None
        if not att: nxt = ('Take the diagnostic (about 15 min)', url_for('assess'))
        else:
            todo = [mid for mid, _w in recs if mid not in pr or not pr[mid]['completed_at']]
            if todo: nxt = (f'Start: {L.M_BY_ID[todo[0]]["title"]}', url_for('module', mid=todo[0]))
        conf = cfg(); wk = L.current_week(conf, datetime.date.today())
        wf = c.execute('SELECT 1 FROM ep_weekly_feedback WHERE user_id=? AND week=?', (uid, wk)).fetchone()
        reflections = [dict(m=L.M_BY_ID[mid], r=r) for mid, r in pr.items() if r['reflection']]
        return render_template('my.html', sc=sc, att=att, pr=pr, sims=sims, apps=apps, recs=recs, strengths=strengths, priorities=priorities, nxt=nxt, M=L.M_BY_ID,
                               S=L.S_BY_ID, week=wk, wf=wf, conf=conf, reflections=reflections, total_modules=len(C.MODULES))

    @app.route('/my/export.json')
    @roles('teacher')
    def my_export():
        c = get_db(); uid = g.user['id']
        rows = lambda q: [dict(r) for r in c.execute(q, (uid,))]
        data = dict(exported_at=db.now(), profile=rows('SELECT stage,grades,years,proficiency,interests,challenges,goals,baseline_conf FROM ep_profiles WHERE user_id=?'),
                    assessments=rows('SELECT attempt_no,at,answers_json,scores_json FROM ep_assess_attempts WHERE user_id=?'), modules=rows('SELECT module_id,completed_at,activity_choice,reflection FROM ep_module_progress WHERE user_id=?'),
                    simulations=rows('SELECT sim_id,attempt_no,at,choice,reasoning,score,reflection FROM ep_sim_attempts WHERE user_id=?'),
                    applications=rows('SELECT module_id,task,planned_date,strategy,status,observations,student_response,challenges,next_step,trainer_feedback FROM ep_applications WHERE user_id=?'),
                    weekly_feedback=rows('SELECT week,usability,relevance,minutes,comment FROM ep_weekly_feedback WHERE user_id=?'))
        db.audit(c, uid, 'export_ep', ''); c.commit()
        return Response(json.dumps(data, ensure_ascii=False, indent=1), mimetype='application/json', headers={'Content-Disposition': 'attachment; filename=elt-empower-portfolio.json'})

    # ------------------------------------------------------------ pilot: feedback, final evaluation, issues
    @app.route('/feedback/week', methods=['GET', 'POST'])
    @roles('teacher')
    @need_profile
    def feedback_week():
        c = get_db(); conf = cfg(); wk = L.current_week(conf, datetime.date.today()); uid = g.user['id']
        if request.method == 'POST':
            f = request.form
            try:
                u, r = int(f['usability']), int(f['relevance']); mins = int(f.get('minutes') or 0)
                assert 1 <= u <= 5 and 1 <= r <= 5 and 0 <= mins <= 600
            except (KeyError, ValueError, AssertionError):
                flash('Please rate both statements from 1 to 5.'); return redirect(url_for('feedback_week'))
            c.execute('INSERT INTO ep_weekly_feedback(user_id,week,at,usability,relevance,minutes,comment) VALUES(?,?,?,?,?,?,?) ON CONFLICT(user_id,week) DO UPDATE SET usability=excluded.usability,relevance=excluded.relevance,minutes=excluded.minutes,comment=excluded.comment,at=excluded.at',
                      (uid, wk, db.now(), u, r, mins, f.get('comment', '')[:600])); c.commit(); flash('Thank you. Your weekly feedback is saved.'); return redirect(url_for('my'))
        prev = c.execute('SELECT * FROM ep_weekly_feedback WHERE user_id=? AND week=?', (uid, wk)).fetchone()
        return render_template('feedback_week.html', week=wk, prev=prev, Q=C.WEEKLY_QUESTIONS)

    @app.route('/feedback/final', methods=['GET', 'POST'])
    @roles('teacher')
    @need_profile
    def feedback_final():
        c = get_db(); uid = g.user['id']
        if request.method == 'POST':
            ans = {}
            for k, _t in C.FINAL_QUESTIONS:
                v = request.form.get(k, type=int)
                if v is None or not 1 <= v <= 5: flash('Please answer every statement (1–5).'); return redirect(url_for('feedback_final'))
                ans[k] = v
            post = {d: min(5, max(1, request.form.get('conf_' + d, 3, type=int))) for d in C.DOMAINS}
            c.execute('INSERT INTO ep_final_eval(user_id,at,answers_json,comment,post_conf) VALUES(?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET at=excluded.at,answers_json=excluded.answers_json,comment=excluded.comment,post_conf=excluded.post_conf',
                      (uid, db.now(), json.dumps(ans), request.form.get('comment', '')[:1000], json.dumps(post))); c.commit()
            flash('Final evaluation saved. Thank you for taking part in the pilot.'); return redirect(url_for('my'))
        return render_template('feedback_final.html', Q=C.FINAL_QUESTIONS, p=profile(), done=c.execute('SELECT 1 FROM ep_final_eval WHERE user_id=?', (uid,)).fetchone())

    @app.route('/issue', methods=['GET', 'POST'])
    @roles('teacher', 'trainer', 'admin')
    def issue():
        c = get_db()
        if request.method == 'POST':
            cat = request.form.get('category'); d = request.form.get('description', '').strip()[:1000]
            if cat not in C.ISSUE_CATEGORIES or len(d) < 10: flash('Choose a category and describe the problem (at least a short sentence).'); return redirect(url_for('issue'))
            c.execute('INSERT INTO ep_issues(user_id,at,category,page,description) VALUES(?,?,?,?,?)', (g.user['id'], db.now(), cat, request.form.get('page', '')[:120], d)); c.commit()
            flash('Issue reported. Thank you.'); return redirect(url_for('home'))
        return render_template('issue.html', cats=C.ISSUE_CATEGORIES, page=request.args.get('page', ''))

    # ------------------------------------------------------------ trainer feedback on classroom applications
    @app.route('/coach', methods=['GET', 'POST'])
    @roles('trainer', 'admin')
    def coach():
        c = get_db()
        if request.method == 'POST':
            aid = request.form.get('aid', type=int); fb = request.form.get('feedback', '').strip()[:1000]
            if aid and len(fb) >= 5:
                c.execute('UPDATE ep_applications SET trainer_feedback=?, trainer_id=?, feedback_at=? WHERE id=? AND request_feedback=1', (fb, g.user['id'], db.now(), aid)); c.commit(); flash('Feedback sent.')
            return redirect(url_for('coach'))
        rows = c.execute("""SELECT a.*, u.is_demo FROM ep_applications a JOIN users u ON u.id=a.user_id WHERE a.request_feedback=1 AND a.status='done' ORDER BY (a.trainer_feedback IS NOT NULL), a.id DESC LIMIT 40""").fetchall()
        return render_template('coach.html', rows=rows, M=L.M_BY_ID)

    # ------------------------------------------------------------ pilot administration and aggregated insights
    def pilot_stats(demo):
        c = get_db(); d = 1 if demo else 0
        teachers = c.execute("SELECT id FROM users WHERE role='teacher' AND is_demo=? AND deleted_at IS NULL", (d,)).fetchall(); ids = [t['id'] for t in teachers]
        n = len(ids); out = dict(n=n, hidden=n < K_MIN)
        if n == 0: return out
        q = ','.join('?' * n)
        one = lambda sql, *a: c.execute(sql, ids + list(a)).fetchone()
        out['onboarded'] = one(f'SELECT COUNT(*) n FROM ep_profiles WHERE user_id IN ({q})')['n']
        out['assessed'] = one(f'SELECT COUNT(DISTINCT user_id) n FROM ep_assess_attempts WHERE user_id IN ({q})')['n']
        out['active_modules'] = one(f'SELECT COUNT(DISTINCT user_id) n FROM ep_module_progress WHERE completed_at IS NOT NULL AND user_id IN ({q})')['n']
        out['modules_done'] = one(f'SELECT COUNT(*) n FROM ep_module_progress WHERE completed_at IS NOT NULL AND user_id IN ({q})')['n']
        out['sim_attempts'] = one(f'SELECT COUNT(*) n FROM ep_sim_attempts WHERE user_id IN ({q})')['n']
        out['sim_users'] = one(f'SELECT COUNT(DISTINCT user_id) n FROM ep_sim_attempts WHERE user_id IN ({q})')['n']
        out['apps_planned'] = one(f'SELECT COUNT(*) n FROM ep_applications WHERE user_id IN ({q})')['n']
        out['apps_done'] = one(f"SELECT COUNT(*) n FROM ep_applications WHERE status='done' AND user_id IN ({q})")['n']
        mod_rows = c.execute(f'SELECT module_id, COUNT(*) n FROM ep_module_progress WHERE completed_at IS NOT NULL AND user_id IN ({q}) GROUP BY module_id', ids).fetchall()
        out['by_module'] = {r['module_id']: r['n'] for r in mod_rows}
        if out['hidden']:
            return out
        # diagnostic: first vs latest attempt per teacher
        first, last = {dd: [] for dd in C.DOMAINS}, {dd: [] for dd in C.DOMAINS}; paired = 0
        for uid in ids:
            rs = c.execute('SELECT scores_json FROM ep_assess_attempts WHERE user_id=? ORDER BY attempt_no', (uid,)).fetchall()
            if not rs: continue
            f0 = json.loads(rs[0]['scores_json'])['domains']
            for dd, v in f0.items(): first[dd].append(v)
            if len(rs) > 1:
                paired += 1
                for dd, v in json.loads(rs[-1]['scores_json'])['domains'].items(): last[dd].append(v)
        out['domain_first'] = {dd: L.mean(v) for dd, v in first.items()}; out['domain_last'] = {dd: L.mean(v) for dd, v in last.items()}; out['paired'] = paired
        ch = {}
        for r in c.execute(f'SELECT challenges FROM ep_profiles WHERE user_id IN ({q})', ids):
            for k in json.loads(r['challenges'] or '[]'): ch[k] = ch.get(k, 0) + 1
        out['challenges'] = sorted(ch.items(), key=lambda x: -x[1])
        out['stage'] = {r['stage']: r['n'] for r in c.execute(f'SELECT stage, COUNT(*) n FROM ep_profiles WHERE user_id IN ({q}) GROUP BY stage', ids)}
        wk = c.execute(f'SELECT week, COUNT(*) n, AVG(usability) u, AVG(relevance) r, AVG(minutes) m FROM ep_weekly_feedback WHERE user_id IN ({q}) GROUP BY week ORDER BY week', ids).fetchall()
        out['weekly'] = [dict(week=r['week'], n=r['n'], usability=round(r['u'], 2), relevance=round(r['r'], 2), minutes=round(r['m'] or 0)) for r in wk]
        out['comments'] = [r['comment'] for r in c.execute(f"SELECT comment FROM ep_weekly_feedback WHERE comment!='' AND user_id IN ({q}) ORDER BY id DESC LIMIT 12", ids)]
        fin = c.execute(f'SELECT answers_json, post_conf, user_id FROM ep_final_eval WHERE user_id IN ({q})', ids).fetchall()
        out['final_n'] = len(fin); agg = {}
        for r in fin:
            for k, v in json.loads(r['answers_json']).items(): agg.setdefault(k, []).append(v)
        out['final'] = {k: L.mean(v) for k, v in agg.items()}
        pre, post = [], []
        for r in fin:
            pc = c.execute('SELECT baseline_conf FROM ep_profiles WHERE user_id=?', (r['user_id'],)).fetchone()
            if pc and pc['baseline_conf']:
                b = json.loads(pc['baseline_conf']); a = json.loads(r['post_conf'] or '{}')
                if a: pre.append(L.mean(list(b.values()))); post.append(L.mean(list(a.values())))
        out['conf_pre'] = L.mean(pre); out['conf_post'] = L.mean(post); out['conf_n'] = len(pre)
        sims = c.execute(f'SELECT sim_id, AVG(score) a, COUNT(*) n FROM ep_sim_attempts WHERE user_id IN ({q}) GROUP BY sim_id', ids).fetchall()
        out['sims'] = {r['sim_id']: (round(r['a'], 2), r['n']) for r in sims}
        ai = c.execute(f"SELECT COUNT(*) n, SUM(abstained) a FROM conversations WHERE user_id IN ({q})", ids).fetchone()
        out['ai'] = dict(n=ai['n'], abstained=ai['a'] or 0)
        return out

    @app.route('/pilot')
    @roles('admin')
    def pilot():
        c = get_db(); demo = request.args.get('demo') == '1'; conf = cfg()
        issues = c.execute("SELECT i.*, u.is_demo, u.role FROM ep_issues i LEFT JOIN users u ON u.id=i.user_id ORDER BY (i.status='open') DESC, i.id DESC LIMIT 50").fetchall()
        issues = [i for i in issues if bool(i['is_demo']) == demo]
        invites = c.execute('SELECT * FROM ep_invites ORDER BY created_at DESC LIMIT 40').fetchall()
        db.audit(c, g.user['id'], 'view_pilot', 'demo' if demo else 'real'); c.commit()
        return render_template('pilot.html', st=pilot_stats(demo), demo=demo, conf=conf, issues=issues, invites=invites, M=L.M_BY_ID, S=L.S_BY_ID, K=K_MIN,
                               plan=L.weekly_plan(conf))

    @app.route('/pilot/config', methods=['POST'])
    @roles('admin')
    def pilot_config():
        c = get_db(); f = request.form; vals = {}
        try:
            w = int(f.get('weeks', '4')); mp = int(f.get('max_participants', '15')); assert 1 <= w <= 12 and 1 <= mp <= 200
            vals.update(weeks=str(w), max_participants=str(mp))
        except (ValueError, AssertionError):
            flash('Weeks must be 1–12 and participants 1–200.'); return redirect(url_for('pilot'))
        vals['name'] = f.get('name', 'ELT Empower pilot')[:80]; vals['require_invite'] = '1' if f.get('require_invite') else '0'
        sd = f.get('start_date', '')
        try: datetime.date.fromisoformat(sd) if sd else None; vals['start_date'] = sd
        except ValueError: flash('Start date must be YYYY-MM-DD.'); return redirect(url_for('pilot'))
        plan = []
        for i in range(w):
            ms = [m.strip() for m in f.get(f'week{i+1}', '').split(',') if m.strip() in L.M_BY_ID]; plan.append(ms)
        vals['plan'] = json.dumps(plan)
        for k, v in vals.items(): c.execute('INSERT INTO ep_pilot_config(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value', (k, v))
        db.audit(c, g.user['id'], 'pilot_config', json.dumps(vals)[:200]); c.commit(); flash('Pilot configuration saved.'); return redirect(url_for('pilot'))

    @app.route('/pilot/invites', methods=['POST'])
    @roles('admin')
    def pilot_invites():
        c = get_db(); n = min(max(request.form.get('count', 5, type=int), 1), 30)
        for _ in range(n): c.execute('INSERT INTO ep_invites(code,stage,created_at) VALUES(?,?,?)', (secrets.token_hex(3).upper(), request.form.get('stage', '')[:20], db.now()))
        c.commit(); flash(f'{n} invitation codes created.'); return redirect(url_for('pilot'))

    @app.route('/pilot/issue/<int:iid>', methods=['POST'])
    @roles('admin')
    def pilot_issue(iid):
        st = request.form.get('status')
        if st not in ('open', 'in_progress', 'resolved'): abort(400)
        get_db().execute('UPDATE ep_issues SET status=? WHERE id=?', (st, iid)); get_db().commit(); return redirect(url_for('pilot'))
