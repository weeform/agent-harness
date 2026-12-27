# Planning Artifacts — Specs and Plans

On-demand detail for writing a spec or a plan. The always-on trigger — when either is
needed, and that skipping the document never skips clarification — lives in
`{{ref:principles/memory/project-conventions.md}}`.

## Paths and Format

- **Spec** — `specs/[descriptive-name].md` (kebab-case). Flow: Spec -> Plan -> Execute.
- **Plan** — `plans/[descriptive-name].md`; 3-5 checkbox tasks, each independently verifiable;
  keep the current task marked.

### Standard Project Tree

Created by `/user:bootstrap-project` step 2; keep it current as the project evolves:

SESSION-BOOTSTRAP.md · DECISIONS.md · HISTORY.md · BACKLOG.md · PROJECT-SUMMARY.md ·
specs/ (completed/, abandoned/) · plans/ (completed/) · research/ · artifacts/ · archive/ · scratch/ (gitignored)

### Research Directory

Topic-first kebab-case: `research/[topic]-findings.md`, `research/[topic]-analysis.md`,
`research/[topic]-dead-end.md`. Before new research, check existing research/ to avoid
duplication.

When a spec is needed, capture the known objective, decisions, and open questions in the file
as understanding develops. Keep material gaps visible; a draft is not permission to start work
that depends on unresolved decisions.

## SESSION-BOOTSTRAP.md Spec References

Any spec in draft / review / executing must be listed under:

## Active Specs
- specs/[name].md (Status: [state])

Remove after terminal state (complete/archived/superseded).

## Lifecycle

States: Draft -> Review -> Approved -> Executing -> Complete (Status in header).

State meanings:
- Draft: creating; clarification ongoing
- Review: awaiting reviewer feedback
- Approved: ready for plan creation
- Executing: plan created, work in progress
- Complete: ready for archival

Terminal handling:
- complete -> specs/completed/ (remove from SESSION-BOOTSTRAP; linked plans -> plans/completed/)
- dropped -> specs/abandoned/ — an orphan spec: file missing, stuck in Draft/Review over 30
  days, or carrying no plan
- superseded -> add a `**Superseded By:**` header and remove from SESSION-BOOTSTRAP

## Templates

- Spec template: {{ref:templates/spec-template.md}}
- Plan template: {{ref:templates/plan-template.md}}
