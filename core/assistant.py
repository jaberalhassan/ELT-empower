"""Professional assistant: retrieve -> decide -> compose with citations.

The prototype has NO language model. `ExtractiveComposer` builds the answer from retrieved
passages with fixed Arabic templates. In production `LLMProvider.generate()` is called with the
same retrieved passages and a grounded-answer prompt (see PRD doc §8); the guardrails below stay.
"""
import json, re
from . import db
from .textutil import split_sentences, tokenize
from .taxonomy import STRATEGIES, COMPETENCIES, GLOSSARY
from .search import expand_query

# Scope gate: the guides also contain student-book exercises (weather, prices, sports...), so a lexical hit alone
# does not prove the question is about teaching. A question must contain at least one teaching-domain term.
_DOMAIN_EXTRA = 'teach teacher teaching student pupil class classroom lesson activity activities learn learner homework grade curriculum plan assess assessment method strategy technique skill exercise pronunciation vocabulary grammar phonics listening speaking reading writing feedback correct mistake error group pair game chant project reflect warm review quiz'
DOMAIN_TERMS = set(tokenize(_DOMAIN_EXTRA)) | {t for v in GLOSSARY.values() for t in tokenize(v)}
MIN_SCORE = 4.0       # below this the assistant abstains
MIN_COVERAGE = 0.40   # share of query terms matched by the best passage
OUT_OF_SCOPE = re.compile(r'درجات (الطلاب|الطلبة)|بيانات (الطلاب|الطلبة)|نتائج (الطلاب|الطلبة) الفرد|رقم الهوية|كلمة المرور|password|national id', re.I)

# fixed, human-authored templates (origin = "مقترح — لم يُراجع")
APPLY_TEMPLATES = {
    'feedback': 'جرّب في الحصة القادمة أن تؤجّل التصحيح أثناء النشاط الطلاقي وتدوّن الأخطاء المتكررة لتعالجها جماعياً في نهايته.',
    'pairwork': 'جرّب أن تحدد للثنائيات دورين واضحين (يسأل / يجيب) ثم تبدّل الأدوار، وتتجول بينهم دون تدخل مباشر.',
    'groupwork': 'جرّب أن تُسند لكل طالب في المجموعة دوراً محدداً حتى لا يهيمن أحدهم على النشاط.',
    'mixed': 'جرّب أن تُعدّ نشاطاً إضافياً قصيراً للمنجزين مبكراً ونسخة مبسّطة للمتعثرين من النشاط نفسه.',
    'chant': 'جرّب أن تبدأ النشيد بإيقاع بطيء مع الإشارة ثم ترفع السرعة تدريجياً.',
    'phonics': 'جرّب أن تنطق الصوت منفرداً مع إبراز حركة الفم، ثم اطلب من الطلبة التكرار قبل ربطه بالكلمة.',
    'warmup': 'جرّب أن يبدأ الدرس بنشاط تمهيدي لا يتجاوز ثلاث دقائق يستدعي معرفة سابقة.',
    'assess': 'جرّب أن تجعل التقويم نشاطاً قصيراً متكرراً لا اختباراً واحداً، وسجّل ملاحظاتك بعد كل نشاط.',
    'game': 'جرّب أن تحدد زمن اللعبة وهدفها اللغوي قبل البدء حتى لا تتحول إلى ترفيه فقط.',
    'roleplay': 'جرّب أن تعرض نموذجاً قصيراً مع طالب متطوع قبل أن تطلب من الثنائيات التمثيل.',
    'reflect': 'جرّب أن تكتب بعد الحصة سطراً واحداً: ما الذي نجح؟ وما الذي ستغيّره؟',
}


class ExtractiveComposer:
    name = 'extractive-template-v0'

    def best_sentences(self, text, qterms, n=2, maxlen=330):
        sents = split_sentences(text) or [text]
        scored = []
        for s in sents:
            toks = set(tokenize(s))
            scored.append((len(toks & qterms), -len(s), s))
        scored.sort(reverse=True)
        picked = [s for sc, _l, s in scored[:n] if sc > 0] or [sents[0]]
        out = ' … '.join(picked)
        return out if len(out) <= maxlen else out[:maxlen].rsplit(' ', 1)[0] + '…'


def answer(conn, index, user_id, question, composer=None):
    composer = composer or ExtractiveComposer()
    q = (question or '').strip()
    result = dict(question=q, abstained=False, reason=None, passages=[], apply=None, model=composer.name)
    if not q:
        result.update(abstained=True, reason='empty'); return _save(conn, user_id, result)
    if OUT_OF_SCOPE.search(q):
        result.update(abstained=True, reason='scope'); return _save(conn, user_id, result)
    toks0, extra0 = expand_query(q)
    if not (set(toks0) | set(extra0)) & DOMAIN_TERMS:
        result.update(abstained=True, reason='scope'); return _save(conn, user_id, result)
    hits = index.search(q, k=4)
    if not hits or hits[0]['score'] < MIN_SCORE or hits[0]['coverage'] < MIN_COVERAGE:
        result.update(abstained=True, reason='weak_evidence'); return _save(conn, user_id, result)
    toks, extra = expand_query(q)
    qset = set(toks) | set(extra)
    for h in hits:
        d = conn.execute('SELECT d.title, s.label, s.unit, c.status FROM chunks c JOIN source_documents d ON d.id=c.doc_id JOIN sections s ON s.id=c.section_id WHERE c.id=?', (h['chunk_id'],)).fetchone()
        tags = [r['tag_key'] for r in conn.execute("SELECT tag_key FROM chunk_tags WHERE chunk_id=? AND tag_type='strategy' ORDER BY confidence DESC", (h['chunk_id'],))]
        result['passages'].append(dict(chunk_id=h['chunk_id'], version=h['version'], book=d['title'], page=h['page'], section=d['label'],
                                       status=d['status'], score=round(h['score'], 2), excerpt=composer.best_sentences(h['text'], qset),
                                       tags=[STRATEGIES[t][0] for t in tags[:3] if t in STRATEGIES]))
    # one generated application tip, from the strongest strategy tag among hits that has a template
    for h in hits:
        for r in conn.execute("SELECT tag_key FROM chunk_tags WHERE chunk_id=? AND tag_type='strategy' ORDER BY confidence DESC", (h['chunk_id'],)):
            if r['tag_key'] in APPLY_TEMPLATES and r['tag_key'] in qset_strategies(qset):
                from . import ep_content
                result['apply'] = dict(text=APPLY_TEMPLATES[r['tag_key']], text_en=ep_content.APPLY_EN.get(r['tag_key']), strategy=STRATEGIES[r['tag_key']][0],
                                       competency=COMPETENCIES[STRATEGIES[r['tag_key']][2]])
                result['coach'] = ep_content.COACH_Q
                break
        if result['apply']: break
    return _save(conn, user_id, result)


def qset_strategies(qset):
    """strategy keys whose trigger words appear among the query terms (keeps the tip relevant to the question)."""
    keys = set()
    for k, (_ar, rx, _c) in STRATEGIES.items():
        if any(re.search(rx, t, re.I) for t in qset):
            keys.add(k)
    return keys


def _save(conn, user_id, result):
    cur = conn.execute('INSERT INTO conversations(user_id,at,question,abstained,answer_json,model) VALUES(?,?,?,?,?,?)',
                       (user_id, db.now(), result['question'], 1 if result['abstained'] else 0, json.dumps(result, ensure_ascii=False), result['model']))
    result['conversation_id'] = cur.lastrowid
    for p in result['passages']:
        conn.execute('INSERT INTO citations(conversation_id,chunk_id,chunk_version,score) VALUES(?,?,?,?)', (cur.lastrowid, p['chunk_id'], p['version'], p['score']))
    conn.execute('INSERT INTO events(at,user_id,kind,meta) VALUES(?,?,?,?)', (db.now(), user_id, 'assistant_abstain' if result['abstained'] else 'assistant_answer', result.get('reason') or ''))
    conn.commit()
    return result
