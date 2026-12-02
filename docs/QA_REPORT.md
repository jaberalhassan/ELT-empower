# Technical and educational testing report (build of 2 Dec 2026)

## What was run
- **36 automated tests, all passing** (`python -m pytest -q tests`): 23 inherited from the earlier prototype (pipeline, search, assistant guardrails, roles, CSRF, k-anonymity, deletion) and 13 new for ELT Empower.
- **Browser check** in headless Chrome at 390 px and 1280 px wide on /my, /assess/result, /module, /lab, /path and /pilot. One real defect found (tables overflowing on phones on the Pilot page) and fixed; no horizontal overflow remains on those pages.

## Coverage against the brief
| Requirement | Result | How tested |
|---|---|---|
| Registration and authentication | Pass | Invite-only registration, one-time codes, duplicate email, weak password, participant limit; login/logout inherited tests |
| Diagnostic | Pass | 16 scenarios render; incomplete submit is refused; scoring checked at 100%, 0% and a constructed profile; formative wording present |
| Personalised recommendations | Pass | A speaking weakness puts the speaking module first; a stated reading challenge lifts the reading module for a strong profile |
| Learning activities (9 modules, 11-part structure) | Pass | Every module page renders and shows objective, curriculum link, activity, reflection, sources, time; activity feedback correct/incorrect |
| Simulations (7) | Pass | Decision requires reasoning; feedback specific to the chosen option; alternatives shown; retry creates attempt 2; reflection saved |
| Progress persistence | Pass | Module, simulation, task and feedback data persist; export contains them |
| AI responses and source accuracy | Partial | Abstains on out-of-scope and personal-data requests; labels teacher-guide vs team-written; **38 source references in modules, diagnostic and lab are checked automatically against the page text.** AI-coach retrieval accuracy on real teacher questions has **not** been tested |
| Administrator permissions | Pass | Teacher, supervisor, principal and trainer get 403 on /pilot; config POST blocked; teacher data not visible to admin; other teachers get 404 on a task URL |
| Pilot privacy | Pass | Admin dashboard hides activity counts below 5 teachers; no names or emails on the dashboard; demo data separate and labelled |
| Mobile responsiveness | Pass (limited) | 390 px checks above; not tested on real devices |
| Accessibility | **Not audited** | Built with labels, skip link, focus outlines, semantic headings, contrast from the earlier palette. No automated or assistive-technology audit has been run |
| Security and privacy risks | Partial | CSRF, role checks, password hashing, HttpOnly/SameSite cookies, audit log, deletion. Open risks listed in `DEPLOY_ADMIN.md` (no rate limiting, reset or email verification; draft privacy notice) |

## Defects found and fixed during this build
1. Diagnostic items had inconsistent score patterns (caught by test) — test now requires exactly one best answer per item.
2. Pilot tables overflowed on phones — fixed.
3. The Pilot dashboard showed activity counts even for a single registered teacher — now hidden below 5 teachers.

## Educational quality: what has and has not been checked
- Every source reference points to a page whose text contains the cited term. **Whether the passage fully supports the sentence in the feedback was judged by the project team, not by an ELT expert.**
- Scenario wording, answer scoring and feedback text are written by the project team. **They have not been reviewed by an ELT specialist or tried with teachers.** Expect disagreement on some "best" answers.
- The diagnostic is formative and unvalidated: 1–2 items per area; thresholds (75% / 60%) are working values.
- Middle school: no Super Goal guide was ingested. Middle-school teachers get elementary/secondary sources, labelled.
- Page numbers are PDF page indexes, not necessarily the page numbers printed in the books.
- Arabic is partial: navigation titles, module/simulation titles and the legacy library pages. Module bodies are English only.

## Not tested
Load, concurrency, backups, real email/identity integration, Google Drive import, any live language model, behaviour in Safari/older Android, screen readers.
