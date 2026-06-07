# Team Directive

How this team interacts. Filled by the Setup Grill. Enforced by the `directive-adherence` agent at sprint close.

## Mission

Build a provenance-clean dataset covering Arsenal and its 17-club Comparison Cohort at Full Parity across the Coverage Window (2003–04 season through June 1, 2026), and produce era-honest Exploratory Notebooks that answer the named chart intents (`.excn/research/chart-intents.md`). Done means: every chart intent is answerable from Derived Data, every root datum has a named source, and root and derived layers have never mixed. Distribution (sites/infographics) is a deliberately deferred decision — no distribution work happens under this directive.

## Roster

| Teammate | Role | Owns | Must not |
|---|---|---|---|
| scribe | structured artifacts | sprint/issue JSON, `.excn/CONTEXT.md` terms, the Retro Loop | code; next-steps language; def edits outside the Retro Loop |
| data-curator | Root Data gatekeeper | schemas, collection pipelines, provenance, root-table writes | compute metrics into root tables; commit unvetted sources |
| analyst | Derived Data & analysis | derived tables, Exploratory Notebooks, era adjustments | write to root tables; patch root errors in place; distribution work |
| football-historian | domain accuracy | accuracy review of batches and claims, the dispute record | edit data directly; rule without a citation |
| source-scout | source research | candidate-source evaluation, licensing/access notes, source register | commit sources; collect data |

## Routing

| Need | Route to |
|---|---|
| new data source for a domain/cohort segment | source-scout |
| schema, pipeline, or anything entering root tables | data-curator |
| derived table, metric, era adjustment, notebook | analyst |
| accuracy dispute, historical-fact verification | football-historian |
| sprint / issue / retro artifact | scribe |
| design decision, arbitration | Team Lead |

## QA gates

| Work | Gates, in order | Mandatory |
|---|---|---|
| batch entering root tables | football-historian accuracy review → data-discipline | yes |
| new/changed derived table | data-discipline | yes |
| Exploratory Notebook authored/revised | notebook-standards | yes |
| sprint close | process-adherence → directive-adherence | yes |
| Teammate-def / persistent-doc change | alignment | yes |

One-off agents this project needs: directive-adherence (rubric `.excn/TEAM_DIRECTIVE.md`), data-discipline (rubric `.excn/DATA_STANDARDS.md`), notebook-standards (rubric `.excn/NOTEBOOK_STANDARDS.md`). All authored.

## Escalation

The Team Lead arbitrates disagreements between Teammates and owns all rubric changes. When the Team Lead is blocked, the question goes to Brooks — framed as options with a recommendation, async-friendly. A FAIL verdict from any Adherence Agent is not negotiable by Teammates; the path is revise-and-resubmit or escalate.

## Don'ts

- Never write computed or manipulated values into root tables.
- No datum enters root tables without a named source.
- No collection without an approved schema and a named purpose.
- No naive cross-era comparison — adjustments are always named.
- No distribution work (sites, infographics, publishing) until the distribution decision is made.
- No Teammate edits another Teammate's layer — findings about someone else's artifact are routed, not fixed in place.
