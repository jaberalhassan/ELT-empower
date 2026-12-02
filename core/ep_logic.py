"""ELT Empower — scoring, pathway personalisation and aggregation helpers (no web code here)."""
import json
from . import ep_content as C

CHALLENGE_DOMAIN = {'instructions': 'management', 'silent': 'speaking', 'vocab_use': 'vocab', 'reading_hard': 'reading', 'mixed': 'differentiation',
                    'errors': 'assessment', 'arabic': 'speaking', 'large': 'management'}
Q_BY_ID = {q['id']: q for q in C.ASSESSMENT}
M_BY_ID = {m['id']: m for m in C.MODULES}
S_BY_ID = {s['id']: s for s in C.SIMS}
STRENGTH_AT, PRIORITY_BELOW = 75, 60  # thresholds on a formative scale; NOT validated cut-offs


def score_answers(answers):
    """answers: {question_id: option_index}. Returns {domain: pct, cross: {clt,pck}, overall, answered}."""
    dom = {d: [0, 0] for d in C.DOMAINS}; cross = {'clt': [0, 0], 'pck': [0, 0]}; n = 0
    for qid, idx in answers.items():
        q = Q_BY_ID.get(qid)
        if not q or not (0 <= idx < len(q['options'])):
            continue
        s = q['options'][idx][1]; n += 1
        dom[q['domain']][0] += s; dom[q['domain']][1] += 2
        for x in q.get('cross', []):
            cross[x][0] += s; cross[x][1] += 2
    pct = lambda a: round(100 * a[0] / a[1]) if a[1] else None
    domains = {d: pct(v) for d, v in dom.items()}
    got = sum(v[0] for v in dom.values()); tot = sum(v[1] for v in dom.values())
    return dict(domains=domains, cross={k: pct(v) for k, v in cross.items()}, overall=round(100 * got / tot) if tot else None, answered=n)


def interpret(scores):
    d = {k: v for k, v in scores['domains'].items() if v is not None}
    strengths = sorted([k for k, v in d.items() if v >= STRENGTH_AT], key=lambda k: -d[k])
    priorities = sorted([k for k, v in d.items() if v < PRIORITY_BELOW], key=lambda k: d[k])
    if not priorities and d:
        priorities = [min(d, key=d.get)]
    return strengths, priorities


def recommend(profile, scores, limit=None):
    """Ordered [(module_id, reason)]. Uses diagnostic gap first, then stated interests and challenges."""
    interests = set(json.loads(profile['interests'] or '[]')) if profile else set()
    chal = set(json.loads(profile['challenges'] or '[]')) if profile else set()
    chal_dom = {CHALLENGE_DOMAIN[c] for c in chal if c in CHALLENGE_DOMAIN}
    out = []
    for m in C.MODULES:
        d = m['domain']; v = scores['domains'].get(d) if scores else None
        gap = (100 - v) if v is not None else 40
        pts = gap + (15 if d in interests else 0) + (12 if d in chal_dom else 0)
        why = []
        if v is not None and v < PRIORITY_BELOW: why.append(f'diagnostic: {v}% in this area')
        if d in chal_dom: why.append('you named a related classroom challenge')
        if d in interests: why.append('you selected this as an interest')
        if not why: why.append('builds on your diagnostic strength' if v is not None and v >= STRENGTH_AT else 'balanced coverage')
        out.append((pts, m['id'], '; '.join(why)))
    out.sort(key=lambda x: -x[0])
    res = [(mid, why) for _p, mid, why in out]
    return res[:limit] if limit else res


def sim_score(sim, choice):
    return C.SCORE[sim['options'][choice][1]]


def current_week(config, today):
    import datetime
    try:
        start = datetime.date.fromisoformat(config.get('start_date') or '')
    except ValueError:
        return 1
    return max(1, min(int(config.get('weeks', '4') or 4), (today - start).days // 7 + 1))


def weekly_plan(config):
    try:
        plan = json.loads(config.get('plan') or '[]')
    except ValueError:
        plan = []
    return [[m for m in wk if m in M_BY_ID] for wk in plan]


def mean(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 2) if xs else None
