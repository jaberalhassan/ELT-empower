# Audit of the existing prototype and prioritised backlog

## Audit (start of this build)
| Area | State at start | Now |
|---|---|---|
| Book processing (4 guides, 1069 passages, tags, review, change log) | **Working** | Kept |
| Library, lesson card, rehearsal, reflection, portfolio (Arabic UI) | **Working** | Kept as "Guides" (Arabic, RTL) |
| Assistant | Working, extractive, Arabic UI, no LLM | English UI, source/suggestion labelling, coaching questions; still no LLM |
| Roles, audit log, CSRF, k-anonymity analytics | **Working** | Kept; new pilot dashboard follows the same rule |
| Profile, diagnostic, pathway, Lab, practice, pilot mode, feedback, issues | Missing | **Built this session** |
| Google Drive import | Placeholder (not enabled) | Still not enabled |
| Language model / RAG | Placeholder | Still not enabled (retrieval is lexical BM25) |
| Competency framework | Trial | Trial |
| Real hosting, email, password reset | Missing | Missing |

## Prioritised next steps
**Before the pilot starts (blockers)**
1. Institute confirms copyright permission and data hosting; privacy notice reviewed legally.
2. ELT specialist reviews the 16 scenarios, 9 modules and 7 simulations (answers, feedback, sources).
3. Ingest Super Goal 1–3 (middle school) and map units/pages properly (unit detection is weak in the current pipeline).
4. Trainer approves the passages cited by modules (or the pilot is explicitly run on demo-approved passages).
5. Add password reset, login rate limiting, HTTPS deployment.

**During or right after the pilot**
6. Manual audit of AI-coach answers (30 answers) and record accuracy.
7. Accessibility audit with an automated tool and at least one screen-reader pass.
8. Fix what teachers report; tune module length and weekly load.

**If the pilot supports continuing**
9. Connect a language model server-side with the same retrieval and abstention rules; evaluate hallucination rate first.
10. Replace the trial competency framework with the Institute's.
11. Google Drive/Institute-approved content import; versioned units, grade and page mapping.
12. Full Arabic localisation of module bodies; Arabic RTL toggle.
13. Move to PostgreSQL, add admin-side data deletion and exports.
14. A comparison design and student-level outcome measures only after ethics and data-protection approval.
