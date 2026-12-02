"""Demo seed: organisations, users and SYNTHETIC activity. Everything here is flagged is_demo=1."""
import random, datetime, json
from werkzeug.security import generate_password_hash
from . import db

DEMO_PASSWORD = 'demo1234'


def seed_demo(conn):
    if conn.execute('SELECT 1 FROM users LIMIT 1').fetchone():
        return
    org = lambda n, k, p=None: conn.execute('INSERT INTO organizations(name,kind,parent_id,is_demo) VALUES(?,?,?,1)', (n, k, p)).lastrowid
    inst = org('المعهد (جهة تجريبية)', 'institute')
    reg = org('إدارة تعليم تجريبية', 'region', inst)
    schools = [org(f'مدرسة تجريبية {i}', 'school', reg) for i in (1, 2, 3)]
    pw = generate_password_hash(DEMO_PASSWORD)
    def user(email, name, role, oid):
        return conn.execute('INSERT INTO users(email,name,pw_hash,role,org_id,is_demo,created_at) VALUES(?,?,?,?,?,1,?)', (email, name, pw, role, oid, db.now())).lastrowid
    user('admin@demo.test', 'مسؤول المعهد (تجريبي)', 'admin', inst)
    user('trainer@demo.test', 'مدرب تربوي (تجريبي)', 'trainer', inst)
    user('supervisor@demo.test', 'مشرف تربوي (تجريبي)', 'supervisor', reg)
    user('principal1@demo.test', 'مدير المدرسة 1 (تجريبي)', 'principal', schools[0])
    user('principal2@demo.test', 'مدير المدرسة 2 (تجريبي)', 'principal', schools[1])
    teachers = []
    for si, n in zip(schools, (6, 5, 2)):
        for j in range(n):
            email = f'teacher{len(teachers)+1}@demo.test'
            uid = user(email, f'معلم تجريبي {len(teachers)+1}', 'teacher', si)
            conn.execute('INSERT INTO teacher_profiles(user_id,stage,subject,grade,experience,priority,consent_at) VALUES(?,?,?,?,?,?,?)',
                         (uid, 'ابتدائي', 'اللغة الإنجليزية', 'غير محدد', ['0-2', '3-7', '8+'][j % 3], ['feedback', 'engagement', 'differentiation'][j % 3], db.now()))
            teachers.append(uid)
    rnd = random.Random(42)
    secs = [r['id'] for r in conn.execute('SELECT id FROM sections WHERE page_to-page_from>=1')]
    today = datetime.date.today()
    for uid in teachers:
        engagement = rnd.choice([0.4, 0.6, 0.8])
        for w in range(6):
            day0 = today - datetime.timedelta(weeks=5 - w)
            for _ in range(rnd.randint(0, 3 if engagement > .5 else 1)):
                at = (datetime.datetime.combine(day0, datetime.time(14, 0)) + datetime.timedelta(days=rnd.randint(0, 4), minutes=rnd.randint(0, 200))).isoformat(sep=' ')
                sid = rnd.choice(secs) if secs else None
                for kind, mins in (('section_open', 1.5), ('rehearsal', 5), ('reflection', 2)) if sid else ():
                    if kind == 'section_open' or rnd.random() < engagement:
                        conn.execute('INSERT INTO events(at,user_id,kind,section_id,minutes,meta) VALUES(?,?,?,?,?,?)', (at, uid, kind, sid, mins, 'synthetic'))
            if rnd.random() < engagement:
                conn.execute('INSERT INTO events(at,user_id,kind,minutes,meta) VALUES(?,?,?,?,?)', (str(day0) + ' 15:00:00', uid, rnd.choice(['assistant_answer', 'assistant_answer', 'assistant_abstain']), 1, 'synthetic'))
    conn.commit()


def seed_ep_demo(conn):
    """SYNTHETIC ELT Empower activity for the demonstration accounts (is_demo=1). Never mixed with real pilot data."""
    import json
    from . import ep_content as C, ep_logic as L
    if conn.execute('SELECT 1 FROM ep_profiles LIMIT 1').fetchone():
        return
    rnd = random.Random(7)
    uids = [r['id'] for r in conn.execute("SELECT id FROM users WHERE role='teacher' AND is_demo=1 ORDER BY id")]
    stages = ['elementary', 'middle', 'secondary']; yrs = ['0-2', '3-7', '8-15', '16+']; chals = [k for k, _ in C.CHALLENGES]
    for i, uid in enumerate(uids):
        conf = {d: rnd.randint(2, 4) for d in C.DOMAINS}
        conn.execute('INSERT INTO ep_profiles(user_id,stage,grades,years,proficiency,interests,challenges,goals,baseline_conf,consent_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                     (uid, stages[i % 3], 'demo', yrs[i % 4], rnd.choice(['B1', 'B2', 'C1']), json.dumps(rnd.sample([k for k, _ in C.INTERESTS], 2)), json.dumps(rnd.sample(chals, 2)),
                      json.dumps(['use_book']), json.dumps(conf), db.now(), db.now()))
        skill = rnd.choice([0.4, 0.6, 0.8])
        ans = {q['id']: (max(range(len(q['options'])), key=lambda k: q['options'][k][1]) if rnd.random() < skill else rnd.randrange(len(q['options']))) for q in C.ASSESSMENT}
        conn.execute('INSERT INTO ep_assess_attempts(user_id,attempt_no,at,answers_json,scores_json) VALUES(?,?,?,?,?)', (uid, 1, db.now(), json.dumps(ans), json.dumps(L.score_answers(ans))))
        for m in rnd.sample(C.MODULES, rnd.randint(2, 7)):
            conn.execute('INSERT INTO ep_module_progress(user_id,module_id,started_at,completed_at,activity_choice,activity_correct,reflection,minutes) VALUES(?,?,?,?,?,?,?,?)',
                         (uid, m['id'], db.now(), db.now(), m['activity']['correct'], 1, '[synthetic demo reflection]', m['minutes']))
        for s in rnd.sample(C.SIMS, rnd.randint(1, 5)):
            ch = rnd.randrange(len(s['options'])); conn.execute('INSERT INTO ep_sim_attempts(user_id,sim_id,attempt_no,at,choice,reasoning,score) VALUES(?,?,?,?,?,?,?)', (uid, s['id'], 1, db.now(), ch, '[synthetic demo reasoning]', L.sim_score(s, ch)))
        for w in range(1, rnd.randint(2, 4) + 1):
            conn.execute('INSERT INTO ep_weekly_feedback(user_id,week,at,usability,relevance,minutes,comment) VALUES(?,?,?,?,?,?,?)', (uid, w, db.now(), rnd.randint(3, 5), rnd.randint(3, 5), rnd.randint(15, 60), '[synthetic demo comment]' if rnd.random() < 0.3 else ''))
        if rnd.random() < 0.7:
            mid = rnd.choice(C.MODULES)['id']
            conn.execute("INSERT INTO ep_applications(user_id,module_id,task,planned_date,strategy,status,observations,student_response,challenges,request_feedback,next_step,created_at,done_at) VALUES(?,?,?,?,?,'done',?,?,?,?,?,?,?)",
                         (uid, mid, C.MODULES[int(mid[1:]) - 1]['tasks'][0], str(datetime.date.today()), 'demo', '[synthetic]', '[synthetic]', '[synthetic]', 1 if rnd.random() < 0.5 else 0, '[synthetic]', db.now(), db.now()))
        if i % 3 == 0:
            ans2 = {k: (max(range(len(C.ASSESSMENT[int(k[1:]) - 1]['options'])), key=lambda j: C.ASSESSMENT[int(k[1:]) - 1]['options'][j][1]) if rnd.random() < min(1, skill + .25) else v) for k, v in ans.items()}
            conn.execute('INSERT INTO ep_assess_attempts(user_id,attempt_no,at,answers_json,scores_json) VALUES(?,?,?,?,?)', (uid, 2, db.now(), json.dumps(ans2), json.dumps(L.score_answers(ans2))))
            conn.execute('INSERT INTO ep_final_eval(user_id,at,answers_json,comment,post_conf) VALUES(?,?,?,?,?)', (uid, db.now(), json.dumps({k: rnd.randint(3, 5) for k, _ in C.FINAL_QUESTIONS}), '[synthetic]', json.dumps({d: min(5, v + 1) for d, v in conf.items()})))
    conn.execute("INSERT INTO ep_issues(user_id,at,category,page,description) VALUES(?,?,?,?,?)", (uids[0], db.now(), 'Other', 'demo', '[synthetic demo issue: example of how a report appears]'))
    conn.commit()
