# Deployment and administrator instructions

## Run locally (evaluation or demonstration)
```
pip install -r requirements.txt
python app.py                  # http://127.0.0.1:5000  (demo accounts, synthetic data)
python -m pytest -q tests      # 36 tests
```
Demo accounts (password `demo1234`): teacher1…12@demo.test, trainer@demo.test, supervisor@demo.test, principal1@demo.test, admin@demo.test. All data on those accounts is synthetic.

## Real pilot instance (no demo accounts)
Use a **separate** instance and database from the demonstration.
```
export ELT_DEMO=0 ELT_DB=/srv/elt/pilot.db ELT_SECRET="$(python -c 'import secrets;print(secrets.token_hex(32))')" ELT_HTTPS=1
python manage.py init
python manage.py create-user admin you@institute.example "Admin Name"
python manage.py create-user trainer coach@institute.example "Trainer Name"
python app.py     # development server only
```
Production: run behind a WSGI server (e.g. `gunicorn 'app:create_app()'`) and a reverse proxy with HTTPS. Set `ELT_HTTPS=1` so session cookies are `Secure`. Back up `ELT_DB` daily.

## Administrator workflow
1. **Pilot → Configure**: name, start date, weeks, weekly module ids, participant limit.
2. Registration is **open** (no invitation code); the participant limit is the only gate. Share the link with the teachers you want, and lower the limit or put the site behind access control if it must stay closed.
3. **Review** (trainer): approve the guide passages that teachers and the AI coach may see. Until a passage is approved it is invisible to teachers.
4. **Pilot** page: watch participation, issues; set issue status. Use **Real** vs **Demonstration** tabs.
5. **Coaching** (trainer): give feedback on tasks where teachers asked for it.
6. Deleting a teacher's data: the teacher can do it from "My growth"; there is no admin-side bulk delete yet.

## Content
- Guides are read from `data/sources/*.pages.json` (page-by-page text extracted from the PDFs). **These files are copyrighted material. Do not publish or share the repository without permission from the rights holders.**
- Google Drive import is **not enabled** (`DriveAdapter` raises "not configured"). To add books, extract text per page to the same JSON format and put the files in `data/sources`, then Admin → Books → run processing. Super Goal 1–3 (middle school) still need to be added this way.
- Competency framework (`core/taxonomy.py`, `core/ep_content.py`) is a trial framework to be replaced by the Institute's.

## AI
No language model is connected. The coach retrieves approved passages and adds team-written templates. A production design would call a model server-side with only the retrieved passages and keep the abstention rules (`core/assistant.py`). Keys must live in server environment variables, never in the browser.

## Known gaps before a real pilot
No password reset, email verification or login rate-limiting; SQLite single-file database; privacy notice is a draft needing legal review; no accessibility audit with assistive technology; hosting location and data-protection requirements not yet confirmed with the Institute.
