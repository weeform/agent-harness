# Harness Scope Split — content vs device settings, and a complete destination-state model

**Status:** Approved
**Author:** weeform (agent-drafted)
**Created:** 2026-11-02
**Reviewers:** Engineer + Architect (spec approval per quality-assurance.md)
**Approvals:**
- Engineer: APPROVED WITH CHANGES (2026-11-02) — changes applied, see "Review Response"
- Architect: APPROVED WITH CHANGES (2026-11-02) — changes applied, see "Review Response"

> **Public edition note (2026-12-25).** This spec describes the tree as it was when it was written:
> it counts three Claude settings variants and cites `records/` files that are not published here.

> **Status: historical spec, marked 2026-12-26.** Approved on 2026-11-02 and kept as written, its
> "Approved" status line included. It is the spec the current engine grew out of: the content axis
> and the destination-state model are implemented in `bin/harness/`, the settings axis it designs
> is not. For the system as it is, read [ARCHITECTURE.md](../../ARCHITECTURE.md).

---

## Objective

Split `deploy` into two orthogonal axes — **content** (deterministic, secret-free, identical on every
device) and **device settings** (gateway/models/paths/secrets, per device) — so that deploying one
agent's content never requires another agent's device credentials; and replace `sync-config`'s
two-world model with a destination-state classifier that has a correct verdict for every state the
engine can actually report.

Answer to the question that motivated this work *(改动成本大吗?)*: Phase 1 ≈ half a day, Phase 2 ≈
2–3 days, Phase 3 ≈ half a day, Phase 4 ≈ 1 hour. The costly part is Phase 2 (see Risks for why the
first estimate was low).

---

## Context

Today's attempt to deploy the opencode adapter on this device (a laptop, workspace
`C:/Users/<user>/github/workspace`) surfaced the defects below. Each is reproducible, not hypothetical.

1. **`cfg render` is all-or-nothing and drags device credentials into content work.** Rendering
   aborted twice before producing anything:
   - `adapters/claude/settings.glm.json: ${secrets.GLM_TOKEN} is whitelisted but not set in state/secrets.env`
   - `unknown template reference ${vars.paths.zai_marketplace_dir}`

   Both are **claude's** device settings; the work at hand was opencode content. They were unblocked
   only by a placeholder secret and a non-existent marketplace path — two pieces of fake state now
   sitting in `state/`. Root cause is in the shared render loop: `render_settings_text` hard-errors at
   `bin/cfg.py:800-801`, `lookup_dotted` at `bin/cfg.py:438-440`, both reached from `do_render`.

2. **`doctor` passing does not mean `render` can run.** `doctor` exited 0 with all three content
   guardrails green (`bin/cfg.py:1575/1587/1597`); `render` failed immediately after. `cmd_doctor`
   contains no secrets check (grep: no `secret` in `bin/cfg.py:1512-1627`), so the gate is ordered
   wrong.

3. **A soft path dependency is rendered into live config.** `vars.yaml paths.workspace` is
   `~/github/weeform/workspace` (the P3 machine's layout); this device has
   `C:/Users/<user>/github/workspace`. `doctor` reports it as `soft, non-blocking`, yet the value is
   written into both `~/.config/opencode/agent-env.json` (`adapters/opencode/agent-env.json.template:3`)
   and claude settings (`adapters/claude/settings.glm.json:12`). The dry-run plan before the fix would
   have replaced this device's correct live value with the wrong one (`~ [plan] ... agent-env.json —
   stale deployed copy: park, redeploy`).

4. **A bare `cfg migrate` is noisy and partly destructive.** Verified with `--dry-run` on this device:
   `{'noop': 25, 'refused': 16, 'planned-park': 1, 'planned-deploy': 16}`. The hazard is not
   overwriting (settings/CLAUDE.md are REFUSED, so a device-managed `settings.json` is safe) but:
   16 refusal lines drown the signal, and `~/.claude/skills/weekly-report` would be **parked and
   replaced by a junction** merely because its content is identical.

5. **`sync-config` has no verdict for a destination cfg never managed.** Its "World 2" is written as a
   claude transition window ("until P3 switches claude to this repo",
   `.agents/skills/sync-config/SKILL.md:21`) and prescribes diffing `canonical/commands` against
   `~/.claude/commands`. On this device that produces false findings, because `~/.claude` here is a
   **legacy real directory tree** (ccr + claude-config frozen 2026-10-27):

   | Claim in `records/DEPLOYMENT-LOG-2026-11-02.md` | This device |
   |---|---|
   | `~/.claude/memory` → junction | real directory, no reparse point |
   | `~/.claude/skills/<name>` ×9 junctions | 13 real dirs, incl. the three the record says were retired (`claude-health-check`, `help-commands`, `session-trace`) |
   | `commands/user/*.md` ×16, flat retired | 18 flat `.md`, incl. `agent-tech.md` / `ai-news.md` |
   | thin `CLAUDE.md` with 11 `@import`s | legacy `Modular config in memory/` |
   | `settings.json.template` deleted | still present |
   | 36 entries parked in `state/parked/20261102-p3-claude-migration/` | no such directory |
   | `cfg status`: claude synced | `state/deploy-manifest.json` deploy = `['opencode']` only |

   **The P3 deployment ran on another machine** (one whose workspace is `~/github/weeform/workspace` —
   ⚠️ inferred, see Q1). The record is a device-scoped fact written into a repo-scoped document with
   no device marker, and it produced the false premise "P3 already landed, so World 2 is obsolete".

6. **"The model an agent uses" has three homes and no owner.** Committed `vars.yaml models.<agent>.*`
   (rendered into `build/`, same everywhere); device `vars.yaml defaults.active_gateway` + per-device
   override (selects a claude settings variant); runtime `~/.config/opencode/opencode.jsonc` (written
   by probe-models, never deployed). One concept, three activation paths, two skills. The spec must
   leave this with **one stated owner per kind of value**, not just move a file.

Repo scale (excludes `.git`, `scratch/`, `__pycache__`, `.pytest_cache`): **261 files / 2.44 MB**;
83 canonical files (9227 md lines), 17 adapter files of which 7 are genuinely agent-specific; engine
1986 lines; 72 tests collected. The complexity is in the engine and the gate sequence, not in content
volume — hence the rejection of an agent-per-repo split. (`canonical/skills` currently holds 11
directories, one of which — `overnight` — is untracked, so any "N of 11" ratio is a moving denominator.)

---

## Ownership Model (the principle this spec establishes)

Three categories, and every value lives in exactly one:

| Category | Meaning | Lives in | Reaches live via | Examples |
|---|---|---|---|---|
| **Content** | Same on every device; reviewed and committed | `canonical/`, `adapters/*/adapter.yaml`, `vars.yaml` (non-path, non-secret) | `build/` → link, or direct reference | memory modules, commands, agents, skills, agent model choice (`models.<agent>`), thin `CLAUDE.md` |
| **Device** | Per machine; secret-bearing possible | `state/vars.local.yaml`, `state/secrets.env` | `state/rendered/<agent>/` → deploy | gateway selection + base_url/models, `paths.*`, secrets, `settings:` entries |
| **Runtime** | Written by an agent/app while running; never committed, never rendered, never synced | live dirs only | the running process | `opencode.jsonc` (probe-models availability flags), `service.json`, `state/parked/`, session logs |

Consequences fixed by this principle (closing Architect F2/F3):

- **Gateway = device.** Gateway selection, base_url and per-gateway model mapping are per-machine
  (`vars.yaml` holds the *default*, `vars.local.yaml` overrides). Unchanged semantics, moved to the
  device axis where it belongs.
- **Agent model choice = content.** `models.<agent>` stays committed and renders into `build/` — every
  device should run the same model for an agent unless the repo says otherwise. A device that must
  differ records it in `vars.local.yaml` under the same key (deep-merge), which is a device override of
  a content default, not a second home.
- **Availability = runtime.** probe-models writes `opencode.jsonc` and never edits repo config; the
  classifier excludes runtime-written files by name (see R1), so it can never report them as drift.

---

## Who Benefits

| Persona | Pain Point | Benefit |
|---------|------------|---------|
| Owner (single operator, several devices) | "Deploy opencode" fails on claude's credentials; device facts leak into live config | Routine deploy is zero-argument, secret-free, and cannot touch another agent's settings |
| Owner returning after weeks | Cannot tell whether a record's deployment state applies to this device | Records name their device; device state lives in `state/` (gitignored) |
| Agent in session | Skill names/descriptions do not say which axis they act on | Four skills, each with one axis and a stated precondition |

---

## Success Criteria

| # | Criterion | Verification Method |
|---|-----------|---------------------|
| 1 | On a device with **no** `state/secrets.env` and no `paths.zai_marketplace_dir`, content deployment of a single agent completes | `tests/test_device_settings.py`: temp STATE_DIR without secrets, content render + migrate dry-run → exit 0 |
| 2 | A path var that renders into a live artifact and does not exist is a hard render error; a path that only a skipped settings entry needs is not | `tests/test_device_settings.py`: bogus `paths.workspace` → non-zero naming the key; bogus `zai_marketplace_dir` with claude settings skipped → exit 0 |
| 3 | `doctor` fails when the device settings entry being rendered needs a secret that is missing | `tests/test_doctor_gates.py`: unset key, run doctor → non-zero, names key + file |
| 4 | Bare `cfg migrate` refuses to run and names the enabled agents; the refusal happens before any render | `tests/test_migrate_args.py`: assert non-zero + message ordering |
| 5 | `cfg status --agent opencode` prints only that agent; unknown agent errors; existing no-arg callers keep working | `tests/test_migrate_args.py` + `tests/test_env_injection.py:151` (empty Namespace) stays green via `getattr` |
| 6 | `sync-harness` classifies every destination into exactly one of the five states (plus a named runtime exclusion list) and never proposes absorbing an unmanaged tree | Doc review of the table; run against this device's `~/.claude` → verdict "state 4 — ask", not "drift" |
| 7 | `cfg status` reports a settings entry skipped by the device explicitly, instead of showing green with no gateway settings | `tests/test_device_settings.py`: skip claude settings, status contains `settings: skipped by device` |
| 8 | Deployment records name the device they describe | `records/DEPLOYMENT-LOG-*` header carries hostname + workspace layout; Q1 supplies the value for the existing record |
| 9 | Routine path after bootstrap: `cfg render` + `cfg migrate <agent>` with no other flags, zero secrets, on a correctly bootstrapped device | Manual run on this device post-migration |

---

## Scope

### In Scope

- `bin/cfg.py`: per-axis render (content / settings) with per-axis bookkeeping; live-bound path
  validation; secrets precondition in `doctor`; `--agent` for `status`; bare-`migrate` refusal;
  skip-by-device for `settings:` entries; status reporting for skipped entries.
- `vars.yaml` / `state/vars.local.yaml` schema: `device.settings.<agent>.enabled: false` (additive;
  defaults to enabled).
- Skills: `deploy-config` → `deploy-harness` (content), new `settings-harness` (device),
  `sync-config` → `sync-harness` (state classifier), `review` → `review-harness`.
- `cfg bootstrap` content: the first-run procedure (DESIGN §6.3 planned, unimplemented) becomes the
  eventual home; an interim `docs/bootstrap-device.md` runbook carries it until then.
- Docs: `DESIGN.md` §6/§10 (including the explicit contract reversal in R3), `docs/env-variables.md`,
  `docs/dependency-map.md`, repo `AGENTS.md` skill table, skill bodies that mention `cfg render`.
- Delete the six dead vars found in the audit (`paths.session_logs`, `paths.cache_dirs`,
  `paths.clone_search_dirs`, `gateways.kimi.models.fable`, `identity.*.git_name`/`git_email`). Note:
  `vars.yaml:45`'s `clone_search_dirs` comment refers to hardcoded paths in `commands/review-pr.md`;
  removing the var does not remove that hardcode — separate debt, tracked in R6.

### Out of Scope

- **The settings axis (gateway / model choice / env / secrets)** — decided out of scope on 2026-11-02.
  Those destinations stay with the old engine (`bin/cfg.py`), which therefore is **not retired** by this
  spec; the two engines coexist under one rule: every destination has exactly one owner.
- Splitting into per-agent repositories (see Alternatives).
- Collapsing the three `settings.*.json` variants into one parameterized template — the delta is 18
  lines across 89/89/90-line files, and the engine's only conditional construct is
  `filter_agent_blocks` (`bin/cfg.py:270`), which is agent-scoped, not gateway-scoped.
- Key-level optionality inside a settings variant: all three variants reference
  `paths.zai_marketplace_dir` (`settings.glm.json:40`, `kimi:40`), so a device that wants
  claude content **and** a claude gateway must still supply it. This spec removes the requirement only
  for devices that skip claude settings; the finer grain is a follow-up (Q6).
- `cfg mem` write side (P3 remains open per `records/DEPLOYMENT-LOG-2026-11-02.md`).
- Changing `probe-models` behaviour; it keeps the availability-only, runtime-write role.
- Migrating **this** device's `~/.claude` to the P3 layout — separate task (Q3).

---

## Alternatives Considered

| Option | Why rejected |
|--------|--------------|
| Split into `opencode-config` + `claude-config` repos with periodic harness-content sync | 61/83 canonical files and 9 of the 11 skill directories are shared; a split duplicates ~90% to isolate 7 adapter files. The previous two-repo arrangement already produced the dedup bill recorded in `personal/logs/2026-10-26.md` ("find-my-bugs ↔ review-pr 逐字重复 62 块/452 行"). Every defect in Context repeats per repo, and drift between copies is invisible. |
| Rename skills only (`*-harness`) | Zero logic change: names are documentation; the engine is `bin/cfg.py` and the skills are entry points. Kept as the last, purely mechanical step so it does not share a commit with semantic change. |
| Make the agent name a strictly-required argument everywhere | The engine already accepts `cfg migrate <agent>` (`bin/cfg.py:1646`); the defect is the unsafe default, not the missing parameter. The chosen fix is "optional with a device-level default **plus** a loud refusal when the set is ambiguous (R3)" — a strictly-required flag adds friction without adding safety, and contradicts the zero-argument routine. |
| Disable the claude agent on this device (`agents.claude.enabled: false`) | Would drop claude content deployment (memory/skills/commands) that this device *does* want; the objection is only to claude's **gateway settings**. Granularity must be the `settings:` entry. |
| Collapse three gateway templates into one | Needs gateway-scoped conditional rendering the engine does not have (it has agent-scoped only, `filter_agent_blocks`). Delta is 18 lines. Deferred, not rejected. |
| Keep two worlds in `sync-config` and only edit the World 2 text | Leaves no verdict for the state this device is actually in (`cfg status = not deployed`, real directory), nor for broken links or partially migrated trees. A text edit cannot express "ask a human", which is the correct action. |
| Put `bootstrap-device` in the skill set as a fifth permanent entry point | A once-per-device procedure in a permanent agent entry point raises the ceremony the user complained about. It becomes `cfg bootstrap`'s content (DESIGN §6.3) with an interim `docs/` runbook. |

---

## Non-Functional Requirements

| Category | Requirement | Rationale |
|----------|-------------|-----------|
| Determinism | Each axis must be byte-identical across two renders on the same checkout, and must not prune the other axis's outputs | `build/` is committed; cross-axis pruning would delete `state/rendered/` for an agent that was not part of this render |
| Secret hygiene | Content axis must never read `state/secrets.env`; device axis must never write secrets into `build/` | DESIGN §10.3 |
| Safety | No silent overwrite or discard; refusal remains the default for unmanaged destinations | §6.4 is why this device's ccr `settings.json` survived |
| Ergonomics | Routine deploy: zero arguments, no secrets, one command per axis | Today's failure was ergonomics masquerading as a bug |
| Idempotence | Re-running either axis is a no-op; a re-render of unchanged settings may park at most one copy per changed file | Existing guarantee; must survive the split |
| Observability | `cfg status` must distinguish `synced`, `skipped by device`, and `not deployed` | A green status that hides "no gateway settings configured" repeats Context 2's false-green |

---

## Requirements

### R1: Destination-state classifier in `sync-harness`

**Observation:** `sync-config` knows two worlds; the engine can report more states than that. Verified
against `cmd_status` (`bin/cfg.py:1821-1828`) and `check_deployed` (`bin/cfg.py:1697-1718`).

**Requirement:** every destination maps to exactly one state, each with its own action. Runtime-written
paths are excluded **by name** so they can never be read as drift.

| # | State | Discriminator | Action |
|---|---|---|---|
| 1 | cfg link, content drift | link valid, repo working tree dirty | **commit** the canonical change |
| 2 | cfg link, link-integrity drift | "recorded link is gone" / "points to X" / dest partially missing | **re-link** via `cfg migrate <agent>`; never commit, never hand-edit |
| 3 | cfg copy, hash mismatch | `cfg status` = hash mismatch | **park + redeploy**; never hand-edit |
| 4 | never managed by cfg, target non-empty | `cfg status` = not deployed, dest exists | **not drift** ⇒ ask the human; bootstrap/migration question |
| 5 | never managed, target absent/empty | `cfg status` = not deployed, dest absent | safe ⇒ normal `cfg migrate <agent>` |
| — | **mixed** (per-target set spans ≥2 states, e.g. 9 junctions + 4 foreign dirs) | status head `drift / incomplete` | report the split per target and **ask**; no bulk action |
| — | **runtime-written** (excluded by name: `opencode.jsonc`, `service.json`, `state/parked/`, session logs) | path matches the exclusion list | not a state — out of sync scope entirely |

**Acceptance Criteria:**
- [ ] The skill body carries the full table (five states + mixed rule + exclusion list) and no
      "World 2" procedural diff.
- [ ] Running it against this device's `~/.claude` yields "state 4 / mixed — ask", citing `cfg status`.
- [ ] The skill states that probe-models writes runtime config and is out of scope.

### R2: Split content from device settings

**Observation:** content deployment cannot run on a device whose claude gateway credentials are
missing, although no content artifact depends on them. The shared render loop is the cause, and the
bookkeeping around it is the trap.

**Requirement:** `deploy-harness` renders and deploys content only (no secrets, no `settings:`
templates); `settings-harness` owns gateway/model/path/secret rendering into `state/rendered/` and its
deployment. A device may skip a `settings:` entry without disabling its agent.

**Implementation Approach** (seam named by file:function):

1. `do_render` (`bin/cfg.py:1278-1301`) — extract the settings-template loop into
   `render_settings_artifacts(manifest, vars_)`. The thin entry (`bin/cfg.py:1303-1315`,
   `entry_artifact_path` at `:850-853`) stays on the **content** axis: it contains no secrets and is a
   content deployment.
2. **Bookkeeping must split with it.** `do_render` currently rebuilds all of `dm["render"]`
   (`:1328-1338`) and then calls `prune_outputs(manifest, previous_settings, rendered_settings)`
   (`:1345`) against `state/rendered` (a managed root, `:1101`). A content-only render that writes
   `rendered_settings = {}` would **physically delete** `state/rendered/claude/settings.glm.json`, and
   the next `cfg migrate claude` would hard-fail at `:1484`. Therefore: per-axis keys
   (`render.content` / `render.settings`), and prune only ever pairs a key with its own previous value.
   No manifest schema bump is required — top-level `schema` is written unconditionally at `:1328`, and
   `render.*` is read by `.get()`.
3. `render_input_paths` (`:1401-1407`) must split by the same axis: it currently lists the active
   settings template as an input, and `cmd_status` (`:1738-1739`) diffs inputs — a content-axis record
   without that entry produces a permanent phantom "new input" (the bug its own comment at `:1398-1400`
   removed once already).
4. `cmd_migrate` (`:1656`) must render the axis of the selected agent(s), not everything.
5. Skip mechanism: `settings_entries(adapter, agent)` (`:746`) gains `vars_=None`; a device declares
   `device.settings.<agent>.enabled: false` in `state/vars.local.yaml`. **Default is enabled** (a
   missing key must never silently disable a gateway on other devices — `lookup_dotted` raises at
   `:438-440`). Namespace it under `device.` because `settings:` already means something different in
   `adapter.yaml`.
6. `cmd_status` (`:1798-1804`) reports `settings: skipped by device` for a skipped entry.
7. Existing tests to rewrite in this phase: `tests/test_env_injection.py:29-35` (the autouse
   `_dummy_secrets` fixture whose comment — "rendering the real manifest also renders the claude
   gateway templates" — is the defect's own evidence), `_vars()` at `:44-47`,
   `test_render_is_device_independent:112` and `test_rendered_settings_are_namespaced_per_agent:124-137`
   (both assert on the shape of `render.rendered_settings`).
8. Live-bound path validation: derive it from the artifacts being rendered — every `${vars.paths.*}`
   that appears in a template being rendered must exist after `~` expansion, else hard error. No new
   schema, and the semantics stay exactly aligned with R2: a path needed only by a skipped settings
   entry is not checked.

**Acceptance Criteria:**
- [ ] Content render + migrate of one agent succeeds with `state/secrets.env` absent (Success #1).
- [ ] A content-only render leaves all `state/rendered/<agent>/` files intact; `prune_outputs` never
      sees another axis's previous value (unit test).
- [ ] `cfg status` after a content-only render reports 0 new inputs (Success: no phantom stale).
- [ ] Skipping claude settings leaves claude content targets deployable, and status says so.
- [ ] The two placeholder debts on this device can be deleted after the split.

### R3: Make the migration boundary loud

**Observation:** bare `migrate` produced 16 refusals and 1 park (Context 4). Note this is an explicit
**contract reversal** of DESIGN.md:202 ("无参=全部") and must be recorded as such.

**Requirement:** `cfg migrate` without an agent argument errors out, listing the enabled agents, and
does so **before** any render. Prose hard-coded counts ("10 skills") are removed.

**Acceptance Criteria:**
- [ ] Bare `cfg migrate` exits non-zero, names the agents, and performs no render (test asserts order).
- [ ] DESIGN.md:202 updated with the reversal noted.
- [ ] No hard-coded target/skill counts remain in the deploy/sync skills.

### R4: First-run procedure as `cfg bootstrap` content

**Observation:** `paths.work_area_default` and `paths.zai_marketplace_dir` live only in
`state/vars.local.yaml`; a fresh device fails render until both exist. Flow C does not mention them,
and a once-per-device procedure does not belong in a permanent skill entry point.

**Requirement:** the first-run procedure becomes the content of `cfg bootstrap` (DESIGN §6.3,
unimplemented) with an interim `docs/bootstrap-device.md` runbook. It lists every device-scoped key
required for a render to succeed, in the order it becomes needed, each with how to obtain it.

**Acceptance Criteria:**
- [ ] The runbook lists `paths.work_area_default`, `paths.workspace` (when it differs from `vars.yaml`),
      `paths.zai_marketplace_dir` (only when claude settings are enabled), and the active gateway secret.
- [ ] Following it on a clean checkout reaches a green `cfg status` without ad-hoc discovery.
- [ ] Skill count after this spec is **4** (`deploy-harness`, `settings-harness`, `sync-harness`,
      `review-harness`), not 5.

### R5: Device-scoped records name their device

**Observation:** `records/DEPLOYMENT-LOG-2026-11-02.md` documents 31 targets deployed on another
machine with no device marker, which produced a false premise on this device.

**Requirement:** deployment records carry `Device: <hostname> · workspace: <layout>` in the header.
Their device-specific content (target inventory, parked-entry list) is the record's value and stays —
this requirement adds identification, it does not strip device facts. Durable per-device state
continues to live in `state/` (gitignored); `records/` answers "what did the repo ship, and where was
it verified".

**Acceptance Criteria:**
- [ ] The existing 2026-11-02 record gains a corrected header naming its device (Q1 supplies it).
- [ ] Guidance updated so future logs start with the header; `docs/dependency-map.md` distinguishes
      repo artifacts from device state.

### R6: Rename and dead-key sweep (mechanical, last)

**Observation:** names do not describe the axis; six vars are unread.

**Requirement:** rename in one commit after R1–R5 land: `deploy-harness`, `settings-harness`,
`sync-harness`, `review-harness`; delete the six dead vars; correct stale references in `AGENTS.md`,
`docs/`, `adapters/opencode/adapter.yaml` comments. `records/` keeps historical names (never rewrite
dated records).

**Acceptance Criteria:**
- [ ] No live reference to the old names (grep excluding `records/`, `.git`, `build/`, `state/`).
- [ ] `cfg render` output unchanged (no dead var is templated); the `review-pr.md` hardcode noted in
      `vars.yaml:45` is tracked as separate debt, not claimed fixed.
- [ ] `.agents/skills/<new>/` exist; `.claude/skills` is a symlink to `.agents/skills` and follows
      automatically (verified 2026-11-02).

---

## Open Questions

| # | Question | Status | Resolution |
|---|----------|--------|------------|
| Q1 | Which machine ran the P3 claude deployment (`~/github/weeform/workspace` layout, not this laptop)? Its name goes into the corrected record header. | OPEN | Owner to confirm; ⚠️ inferred = another machine |
| Q2 | Gateway selection: device-scoped default + per-device override, or repo-level single value? | RESOLVED by Ownership Model | Device axis; a repo-level-only value would force committing device facts. `vars.yaml` keeps the default, `vars.local.yaml` overrides. |
| Q3 | Does this device's `~/.claude` migration belong here or as a follow-up? | OPEN — recommend follow-up | Follow-up plan via the `cfg bootstrap` runbook, using the P3 machine's parked-entry experience as the playbook |
| Q4 | Naming of the device-settings skill: `settings-harness` vs `device-settings` vs `switch-gateway` | OPEN | Recommendation: `settings-harness` (family consistency) |
| Q5 | Should live-bound path validation live in `doctor`, `render`, or both? | RESOLVED by R2.8 | `render` (derived from artifacts being rendered); `doctor` keeps the secret check only |
| Q6 | Key-level optionality inside a settings variant (all three need `zai_marketplace_dir`) | OPEN | Follow-up: optional-block rendering or per-key defaults; out of scope here |
| Q7 | Is `review-harness` the right name, given it reviews repo artifacts, engine code and records — not just the harness? | OPEN — owner preference | Owner chose `review-harness` for disambiguation from `/review-pr`; Architect's counter-proposal is `review-config`. Recorded, not changed. |

---

## Dependencies

| Dependency | Type | Status | Impact if Unmet |
|------------|------|--------|-----------------|
| `state/deploy-manifest.json` `render.*` shape | Required | Complete | Per-axis keys are additive; no schema bump (verified `bin/cfg.py:1328`, `.get()` readers) |
| Existing test suite (`pytest tests -q`, 72 collected) | Required | Complete | Phase 2 must rewrite 4 fixtures/tests (R2.7) |
| P3 machine state (its `vars.local.yaml`, its manifest, its `cfg status`) | Required for R2/R5 verification | Pending (Q1) | Cannot validate cross-device safety; see Risks |

---

## Risks

| Risk | Likelihood | Impact | Mitigation |
|------|------------|--------|------------|
| Splitting render breaks the P3 machine's claude settings deployment | Medium | High | The failure mode is cross-axis pruning, not content drift. Verify: (1) render the settings axis with a snapshot of the P3 device's `vars.local.yaml` + dummy secrets and compare hashes against its manifest `render.rendered_settings`; (2) back up its `state/deploy-manifest.json` + `state/rendered/`, then run `cfg status` before/after — acceptance = still `synced`, 0 parks; (3) documented rollback = restore both from backup; (4) expect at most one park per file if a hash differs while content is equivalent |
| Content axis records inputs that belong to the settings axis → permanent phantom "new input" | High if missed | Medium | R2.3 splits `render_input_paths`; test asserts 0 new inputs after a content-only render |
| Manifest schema change silently invalidates device state | Low (no bump needed) | Medium | Per-axis keys under `render.*`, read by `.get()`; test with this device's existing manifest |
| Rename done before semantics = two renames | High if ordered wrong | Low | R6 last, single commit |
| Classifier still guesses at mixed states | Medium | Medium | Mixed is an explicit state whose only action is "report per target and ask"; tested against this device's `~/.claude` |
| Skill count grows; ceremony increases | Medium | Low | 4 skills (not 5); bootstrap is `cfg bootstrap` content; daily path stays `cfg migrate <agent>` |

---

## Delivery Phases

| Phase | Scope | Deliverables | Effort |
|-------|-------|--------------|--------|
| Phase 1 | R1 + R3 | Five-state classifier skill; bare-migrate refusal (~5 lines at `bin/cfg.py:1646`) + DESIGN §6 reversal note; count cleanup | ~half a day |
| Phase 2 | R2 | Per-axis render + bookkeeping (`render.content` / `render.settings`), input-path split, migrate axis selection, device skip + status reporting, live-bound path gate, 4 fixtures/tests rewritten, CLI surface for the two axes decided and documented in the skill bodies | ~2–3 days (was budgeted as the largest chunk; the seam list above is why the first estimate was low) |
| Phase 3 | R4 + R5 | `cfg bootstrap` content + interim runbook; record headers + `docs/dependency-map.md` split of repo vs device state | ~half a day |
| Phase 4 | R6 | Rename + dead-key sweep, single commit | ~1 hour |

---

## Clarification Summary

**Convergence:** C1 (scope), C2 (alternatives), C3 (cost) after the session exchange of 2026-11-02.

**Key Clarifications:**
- Proposed per-agent repo split → **rejected** on measured sharing (61/83 files, 9/11 skills) and the
  prior two-repo dedup cost.
- Proposed required agent argument → **not adopted**; device declaration is the default, and the
  ambiguity case gets a loud refusal (R3) instead of a mandatory flag.
- Proposed agent-level `enabled: false` for claude here → **not adopted**; only claude's settings are
  unwanted on this device.
- P3 "already landed" premise → **false on this device**; the deployment ran elsewhere (Context 5).
- `review` → `review-harness` accepted for disambiguation from `/review-pr`, despite the residual
  naming imprecision (Q7).

**Open Gaps:** Q1, Q3, Q4, Q6, Q7 carried into the Open Questions table.

---

## Review Response (2026-11-02)

Engineer and Architect both returned **Approved with changes**. Changes applied:

| Finding | Resolution |
|---|---|
| E-H1 cross-axis pruning deletes `state/rendered/` | R2.2: per-axis `render.content` / `render.settings`, prune pairs within one axis; no schema bump (Dependencies + Risks corrected) |
| E-H2 `render_input_paths` not split → phantom stale | R2.3 + Risk row + acceptance criterion |
| E-H3 weak cross-device mitigation | Risks row 1 replaced with the four-step hash/manifest/status/park-limit checklist |
| E-H4 thin entry mixed into `rendered_settings`; two tests break | R2.1 (thin entry = content) + R2.7 (tests enumerated) + Phase 2 effort raised to 2–3 days |
| E-M1 `cmd_migrate` renders everything; DESIGN.md:202 contract reversal | R2.4 + R3 (reversal stated explicitly) |
| E-M2 `cfg deploy` does not exist | Success #8/#9 now use `cfg migrate <agent>` |
| E-M3 `status --agent` must not break the empty-Namespace test | Success #5 names `getattr` + the existing test |
| E-M4 skip mechanism details | R2.5 (`vars_=None`, default enabled, `device.settings.` namespace) + R2.6 status reporting + Success #7 |
| E-M5 no declaration mechanism for live-bound paths | R2.8 (derive from artifacts being rendered) + Q5 resolved |
| E-M6 Phase 2 omissions (fixtures, CLI surface, skill prose) | R2.7, Phase 2 deliverable "CLI surface decided", Scope line for skill bodies |
| E-M7 key-level optionality unsolved | Scope "Out of Scope" + Q6 |
| E-L1 "no conditional rendering" imprecise | Alternatives row 5 now says agent-scoped `filter_agent_blocks` only |
| E-L2 skills denominator drifting | Context repo-scale sentence notes `overnight` is untracked |
| E-L3 `clone_search_dirs` comment hides a separate hardcode | R6 acceptance + Scope note |
| E-L4 file count 276 vs 261 | Context now 261 files / 2.44 MB with exclusions listed |
| A-F1 classifier not exhaustive (broken link, mixed, foreign files) | R1 five states + mixed rule; state 2 separates link-integrity drift from content drift |
| A-F2 no single tenant of truth for "the model" | New **Ownership Model** section: content / device / runtime, each value assigned once |
| A-F3 runtime state excluded by prose only | Ownership Model third category + R1 named exclusion list |
| A-F4 `cfg deploy` undefined | Same as E-M2 |
| A-F5 `bootstrap-device` as a permanent skill | R4 reframed to `cfg bootstrap` content + interim runbook; skill count 3 → **4** |
| A-F6 R5 over-corrects `records/` | R5 prose softened: header added, device-specific content preserved |
| A-N1 Alternative 3 reasoning contradicted by R3 | Row rewritten: "optional with device default + loud refusal" vs "strictly required" |
| A-N2 `review-harness` naming | Kept per owner preference, recorded as Q7 with the counter-proposal |
| A-N3 no cost estimate | Objective + Delivery Phases now carry per-phase effort |
