"""Lesson card + micro-learning builders. Everything here is derived from APPROVED chunks."""
import re
from collections import Counter
from .taxonomy import STRATEGIES, COMPETENCIES
from .textutil import split_sentences

_IMPERATIVE = re.compile(r'^(Have|Ask|Tell|Play|Write|Say|Show|Point|Put|Remind|Encourage|Check|Explain|Model|Demonstrate|Divide|Give|Let|Make|Draw|Read|Chant|Sing|Invite|Elicit|Review|Monitor|Circulate|Create|Use|Walk|Call|Hand|Pair|Repeat|Practice|Introduce|Display|Start|Set|Allow|Choose|Help|Do|Get)\b')

# Scenarios are PROPOSED content (origin: project team), each tied to a guide passage that supports the best option.
SCENARIOS = {
    'feedback': dict(
        title='خطأ متكرر أثناء نشاط ثنائي',
        situation='أثناء نشاط محادثة ثنائي، يكرر أحد الطلبة جملة خاطئة مثل «He go to school» بينما بقية الطلبة منهمكون في النشاط. ماذا تفعل؟ (الجملة مثال توضيحي من فريق المشروع).',
        options=['أوقف النشاط وأصحح الجملة أمام الصف فوراً.', 'أدوّن الخطأ في قائمة وأعالجه مع الصف بعد انتهاء النشاط.', 'أتجاهل الأخطاء كلها حتى نهاية الأسبوع.'],
        best=1, basis=('Mega Goal 3', 15), why='يوصي الدليل بعدم مقاطعة الطلبة أثناء النشاط الثنائي أو الجماعي، وبتدوين الأخطاء الجوهرية ثم إعادة تدريسها بعد انتهائه.'),
    'pairwork': dict(
        title='الثنائيات نفسها دائماً',
        situation='تلاحظ أن الثنائيات نفسها تعمل معاً في كل حصة، وأن بعضها يتحدث بالعربية أو يخرج عن المهمة. ما الإجراء الأنسب؟',
        options=['أترك الأمر لأن الطلبة يفضّلون العمل مع أصدقائهم.', 'أتجول بين الثنائيات للتأكد من استخدامهم الإنجليزية، وأضع نظاماً لتبديل الشركاء.', 'أنهي العمل الثنائي وأعتمد على الشرح المباشر فقط.'],
        best=1, basis=('Mega Goal 3', 26), why='ينص الدليل على التجول للتحقق من استخدام الإنجليزية والالتزام بالمهمة، وعلى وضع نظام يضمن تبديل الشركاء.'),
    'mixed': dict(
        title='صف كبير وصاخب',
        situation='صفك كبير العدد، والنشاط المقرر يتطلب حركة وأصواتاً. تخشى الفوضى. ما الأنسب؟',
        options=['ألغي النشاط وأكتفي بالشرح.', 'أبحث في دليل الدرس عن خيارات «الصف الصغير/الكبير/الهادئ» وأكيّف النشاط وفقها.', 'أنفذ النشاط كما هو دون تعديل وأقبل الضوضاء.'],
        best=1, basis=('We Can! 1', 11), why='يذكر الدليل أنه يقدّم نصائح لتعديل الأنشطة بحسب حجم الصف (صغير/كبير/هادئ).'),
}
STRATEGY_TO_SCENARIO = {'feedback': 'feedback', 'pairwork': 'pairwork', 'groupwork': 'pairwork', 'mixed': 'mixed', 'warmup': 'mixed'}


def section_overview(conn, section_id):
    sec = conn.execute('SELECT s.*, d.title AS book, d.grade_label, d.stage_label, d.subject FROM sections s JOIN source_documents d ON d.id=s.doc_id WHERE s.id=?', (section_id,)).fetchone()
    if not sec:
        return None
    chunks = conn.execute("SELECT id,page,text,status,version FROM chunks WHERE section_id=? AND status IN ('approved','approved_seed') AND quality='ok' ORDER BY page,seq", (section_id,)).fetchall()
    tag_counts = Counter()
    for c in chunks:
        for r in conn.execute("SELECT tag_key FROM chunk_tags WHERE chunk_id=? AND tag_type='strategy'", (c['id'],)):
            tag_counts[r['tag_key']] += 1
    actions, seen_pages = [], Counter()
    for c in chunks:
        for s in split_sentences(c['text']):
            if 40 <= len(s) <= 260 and _IMPERATIVE.match(s) and seen_pages[c['page']] < 2:
                actions.append(dict(text=s, page=c['page'], chunk_id=c['id'], status=c['status']))
                seen_pages[c['page']] += 1
    strategies = [dict(key=k, label=STRATEGIES[k][0], n=n, competency=COMPETENCIES[STRATEGIES[k][2]]) for k, n in tag_counts.most_common(5) if k in STRATEGIES]
    competencies = sorted({s['competency'] for s in strategies})
    scen_key = next((STRATEGY_TO_SCENARIO[s['key']] for s in strategies if s['key'] in STRATEGY_TO_SCENARIO), 'feedback')
    return dict(section=dict(sec), n_chunks=len(chunks), actions=actions[:6], strategies=strategies, competencies=competencies,
                scenario_key=scen_key, scenario=SCENARIOS[scen_key], seed_only=any(c['status'] == 'approved_seed' for c in chunks))
