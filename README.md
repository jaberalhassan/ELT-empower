# ELT Empower | تمكين — pilot MVP (Flask)

Empowering Teachers. Transforming Learning. A curriculum-based professional development prototype for EFL teachers (Know → Practice → Reflect → Grow).
**Pilot prototype, not a finished product, not an official NIEPD product. No claim about student achievement is made or supported.**

## What works
Open registration (capped) · Profile · 16-scenario formative diagnostic · personalised path (9 modules) · Lab (7 simulations) · AI coach (extractive, labelled, abstains) · Practice & Reflect with trainer feedback · teacher growth page, export and deletion · pilot mode (config, invites, weekly feedback, final evaluation, issue reports, aggregated admin dashboard) · legacy Arabic guide library (book processing, review, lesson cards).
## What is not real
No language model · Google Drive import not enabled · middle-school guides (Super Goal) not ingested · scenarios and feedback not yet reviewed by an ELT specialist · competency framework is a trial · demo accounts and demo dashboard data are synthetic.

See `docs/`: PILOT_PLAN, EVALUATION, QA_REPORT, DEPLOY_ADMIN, BACKLOG, DECISION_LOG.

## Run
```
pip install -r requirements.txt
python app.py        # demo accounts, password demo1234 (see login page)
python -m pytest -q tests
```
Real pilot instance: see `docs/DEPLOY_ADMIN.md` and `manage.py`.

---
## ملاحظات النموذج الأول (القديم)
## التشغيل
```
pip install -r requirements.txt
python app.py            # http://127.0.0.1:5000  (أول تشغيل يعالج الكتب ويبني data/dars.db)
python -m pytest -q tests
```
كلمة مرور كل الحسابات التجريبية: `demo1234` (انظر شاشة الدخول).

## ما يعمل فعلاً
- معالجة الكتب من `data/sources/*.pages.json` (استخراج نصي بحسب الصفحة): تنظيف، تقسيم إلى مقاطع، وسم آلي، تقرير جودة، بصمة SHA-256، إصدارات، سجل تغييرات.
- مراجعة المقاطع واعتمادها/رفضها (بسجل)، ولا يرى المعلم إلا المعتمد.
- مكتبة وبحث (BM25 + معجم عربي→إنجليزي)، بطاقة درس، بروفة، مساعد باستشهاد وامتناع، تأمل، ملف إنجاز، تصدير وحذف.
- صلاحيات خمسة أدوار، سجل تدقيق، حماية CSRF، تحليلات مجمّعة بعتبة إخفاء ٥.

## ما لا يعمل أو ليس حقيقياً
- **تكامل Google Drive غير مفعّل** (`DriveAdapter` يرفع `NotConfigured`). المعالجة تقرأ ملفات JSON المحلية.
- **لا نموذج لغوي**: المساعد يعرض مقتطفات من الدليل وقالباً ثابتاً للاقتراح (`ExtractiveComposer`).
- **اعتماد المقاطع تجريبي** (`approved_seed`) لأغراض العرض، وليس مراجعة بشرية.
- **المستخدمون والمدارس والنشاط في التحليلات بيانات وهمية** (`is_demo=1`، `meta='synthetic'`).
- **إطار الكفايات المهنية تجريبي** (`core/taxonomy.py`) ويُستبدل بالإطار المعتمد.
- **السيناريوهات (٣) والأخطاء/القوالب مقترحة من فريق المشروع** ولم تُراجَع من خبير.
- المرحلة/الصف للكتب غير متحقق منهما إلا حيث ذُكر صراحةً في الدليل.
- ملفات `data/sources` مستخرجة من أدلة معلم محمية بحقوق النشر؛ لا تُنشر قبل توثيق الإذن.
