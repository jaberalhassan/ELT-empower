# ELT Empower — decision log (as of 2 Dec 2026)

## Completed
- Strategic proposal document (24 sections), 15-slide executive deck, one-page summary (earlier).
- Teaser website "ELT Empower | تمكين" (Design artifact).
- Pilot MVP: Profile, Assess, Path, Lab, AI coach (extractive), Practice & Reflect, Insights, pilot mode (this build). 36 passing tests.

## Decisions taken by the team (reversible; for approval if you disagree)
| # | Decision | Reason |
|---|---|---|
| D1 | Keep the existing Flask/SQLite stack instead of moving to Next.js/Supabase | The brief says use the established stack; it already had pipeline, roles, tests; fastest route to something teachers can try |
| D2 | English-first UI for the new modules, Arabic labels/titles; legacy library stays Arabic RTL | Brief: English primary, Arabic optional |
| D3 | Source references = PDF page index, checked by automated test | Prevent invented citations |
| D4 | Items with no verified book source are labelled "professional recommendation" | Distinguish official content from team advice |
| D5 | Adaptive pathway is rule-based ordering, not AI | Evidence for adaptive paths is weakest; keep it simple and inspectable |
| D6 | Aggregates hidden below 5 teachers; no rankings; demo data separated | Privacy in a small pilot |
| D7 | Teachers see only approved passages; production starts with all passages "draft" | Human review before use |

## Assumptions
A1 We Can! 1/3 and TopGoal 2 are elementary (folder name and guide text); Mega Goal 3 is secondary (folder name). A2 Four-week pilot with ~15 teachers is acceptable to the Institute. A3 Teachers have reliable internet and a phone or laptop.

## Open questions requiring human decision
Q1 Does the Institute permit use of the guide text in the pilot, and under what licence? Q2 Where may pilot data be hosted? Q3 Which competency framework is official? Q4 Who reviews content (named ELT specialist) and how many passages? Q5 Is the pilot EFL-only (as this site) or multi-subject (as the earlier proposal document)? Q6 Is the NIEPD name and relationship to be used in public materials, and is "ELT Empower" an approved name?

## Risks
Content not reviewed by an expert (high); copyright (high); middle-school sources missing (medium); small sample cannot show impact (certain, by design); AI coach lexical retrieval may mislead (medium; abstention + labelling mitigate); teacher time burden (medium; ≤60 min/week target).

## Recommended next steps
See `BACKLOG.md` (items 1–5 are blockers before any real teacher uses it).
