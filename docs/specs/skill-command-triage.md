# Skill ↔ Command 归属审计（canonical/skills 全量）

**Status:** Complete
<!-- Valid states: Draft | Review | Approved | Executing | Complete -->
**Author:** opencode session（2026-11-04）
**Created:** 2026-11-04
**Reviewers:** Engineer + one of (Architect OR Researcher)，per quality-assurance.md Spec Approval
**Approvals:**
- [Engineer]: Complete by execution (2026-11-05)

> **Status: historical record, marked 2026-12-26.** The triage of 2026-11-04/05 that decided which skills became commands, kept as written. The current split — 5 skills and 23 commands — descends from it; the system as it is described in [ARCHITECTURE.md](../../ARCHITECTURE.md).

---

## Objective

给 `canonical/skills/` 下全部内容一个可复用的归属判据与逐项结论：哪些该变成 `commands/user/` 下的命令、哪些必须留在 skill、哪些要拆分；并消除"同一个文件在不同 agent 里语义不同"的隐性假设。

> 2026-11-05 执行备注：daily-routine / weekly-report 已按用户决策迁移到 workspace 仓（不在本仓保留）；本 spec 的 skill->command 落地范围对应剩余 action skills（overnight / probe-models / workspace-manager / company-git）。

---

## Context

**触发点**：`daily-routine` 用 Claude 私有字段 `disable-model-invocation: true` 表达"只许人手动触发"。

- 该字段在 Claude Code 里是合法 skill frontmatter（生效：描述不进上下文、模型不能自己加载），在 opencode 里**文档没写**（docs 列出的只有 name/description/license/compatibility/metadata，并称未知字段被忽略）。
- 实测（2026-11-04，v2.2.5，两个仅差该字段的 probe skill）：带字段的那个**不暴露给模型**，删掉字段后立即出现在 available skills。即 **opencode 也生效，但两条来源都不可信**（文档说忽略、二进制里没有该字面量）。
- 更关键的是结果：opencode 里 skill 只能由模型的 `skill` 工具加载，没有"用户输入 `/skill-name`"的入口（⚠️ inferred，未实测 `/daily-routine` 补全）。于是 `daily-routine` 在 opencode 侧**谁都不能调** —— 模型看不见它，人也没有入口。

**两条结构约束**（本仓库自己的规则，已实现，非偏好）：

| | skills | commands |
|---|---|---|
| 渲染 | 逐字节拷贝区：不许命令语法、不许 `<!-- agent -->` 条件块、不许按 agent 裁剪 frontmatter | 渲染区：`/user:<id>` 按方言投影（claude `/user:x` ↔ opencode `/x`）、frontmatter 按 adapter 裁剪 |
| 附属物 | 可以有子文件（`agents/`、`scripts/`），但**正文引用它们没有统一槽位**（现状混用 `{{home}}` 与 `{{ref:}}`） | 单个 .md，可 `{{ref:}}` 引用 templates/scripts |
| 触发 | 模型按 description 自行加载（可被字段收紧） | 用户输入 `/name`；Claude 侧模型也能经 SlashCommand 调，opencode 侧只能人打 |

**现状数据**：

- `canonical/skills/` 有 **11** 个目录，`manifest.yaml` 写的是"10 skills" → `overnight` 既不在 opencode 的 `skills:` 列表、也不在 claude 的 → **部署不到任何 agent，是死内容**。
- 部署面：opencode 10（无 overnight），claude 9（无 overnight、无 probe-models）。
- `log` 被 6 个命令 + 4 个 memory 引用；`todo` 被 4 个 memory + 1 个 template 引用；三个 fallback 协议被 `entry.md` / `error-handling.md` 引用。

---

## 判据（本 spec 的核心产物）

按顺序问四个问题，第一个答"是"的即为归属：

| # | 问题 | 是 → | 为什么 |
|---|---|---|---|
| 1 | 是不是**只有人**该决定它何时开始（有副作用 / 会改文件 / 会 spawn / 花钱）？ | **command** | 模型不该猜时机；command 天然是人按的 |
| 2 | 它要不要**引用其他命令/工作流**，或需要**按 agent 投影语法与 frontmatter**？ | **command** | 拷贝区做不到，只能靠写 prose 让模型猜 |
| 3 | 它是不是**模型该自己想起来**的知识/协议（"当症状跨组件时按这个流程"）？ | **skill** | skill 的全部价值就是被自动想起；挪成 command 等于要求人先记得有它 |
| 4 | 是否需要**参数**（`$ARGUMENTS`/`argument-hint`）或**工具白名单**（`allowed-tools`）？ | **command** | skill 侧这些字段在 opencode 一律无效 |

补充判据：**入口型内容一律 command**。人什么时候开始做一件事，是命令的语义，不是技能的语义；把入口放 skill 里，最后一定要靠一个私有字段把它包成"伪命令"，这就是 `daily-routine` 现在的处境。

---

## 逐项结论

| # | skill | 行数 | 附属 | `dmi` | 被引用 | 判定 | 理由 |
|---|---|---|---|---|---|---|---|
| 1 | `overnight` | 74 | — | ✅ | 0（未部署） | **command（必须）** | 已经是命令写法：`argument-hint`、`$ARGUMENTS`、`allowed-tools`/`disallowed-tools`、只许人调。而且从没部署过 |
| 2 | `daily-routine` | 259 | `agents/` ×2 | ✅ | subagents.md | **command + 2 templates** | 入口 + 副作用 + 引用 `/log`、`weekly-report`；opencode 侧当前不可达 |
| 3 | `weekly-report` | 95 | — | — | daily-routine | **command** | 明确动作 + 写文件；被 daily-routine 以 `/user:weekly-report` 显式调用比"skill 里写 `/weekly-report`"稳 |
| 4 | `probe-models` | 85 | `scripts/probe-models.mjs` | — | 0 | **command + scripts/** | 纯动作、有参数（`--provider/--dry-run/--keep/--enable-ok`）、有脚本；参数只有 command 能表达 |
| 5 | `workspace-manager` | 99 | — | — | 0 | **command（拆分）** | 4 个显式动作（status / archive / backup / clean），都要确认；动作性与破坏性都高，值一个明确入口 |
| 6 | `company-git` | 61 | — | — | 0 | **command（可选）** | 纯动作、无附属；收益小（触发词已经够用），列为可选 |
| 7 | `log` | 93 | — | — | 6 命令 + 4 memory | **保持 skill** | "记录一下"这种自然触发是核心用法；被大量命令/memory 按名字引用 |
| 8 | `todo` | 86 | — | — | 4 memory + template | **保持 skill** | 读多写少；"我现在该干什么"是典型自然触发 |
| 9 | `investigation-protocol` | 23 | — | — | entry + error-handling | **保持 skill** | Fallback 协议的语义就是"模型自己想起来" |
| 10 | `workflow-discipline` | 18 | — | — | entry + error-handling | **保持 skill** | 同上 |
| 11 | `subagent-delegation` | 19 | — | — | entry | **保持 skill** | 同上（SCOPE CHECK 门） |

**结论规模**：11 → 5 个 skill + 6 个命令（其中 overnight 是"搬家"，实际新增 5 个命令）。skill 面只剩"模型该自己想起来的东西"，边界第一次变干净。

---

## Alternatives Considered

| Option | Why rejected |
|--------|--------------|
| 全部转 command（"command 更简单"） | 三个 fallback 协议、`log`、`todo` 的价值就在自动想起；转成 command 后要求人先记得 `/user:subagent-delegation`，等于把门禁下线。判据 Q3 明确否掉 |
| 全部留 skill，只加 `disable-model-invocation` 控制 | 这正是当前问题的来源：字段是 agent 私有语义，在另一个 agent 里行为不同（本次实测：opencode 生效但文档否认），而且 opencode 没有"人调 skill"的入口，等于静默下线 |
| 保留 skill 目录，但把"入口"章节抽成 command 去调用它 | 两处维护同一流程；而且 command 调 skill 时 skill 必须模型可见，`disable-model-invocation` 又得上，绕回问题 |
| 只修 `daily-routine`，其余不动 | 判据不落地，下一个入口型 skill 还会重演（`overnight` 已经在重演：写法是命令、位置是技能、还没部署） |

---

## Requirements

### R1: `overnight` 归位（可与任意阶段并行）

**Observation:** 写法是命令、位置是技能、两个 adapter 都不部署 → 内容死掉。

**Requirement:** 移到 `canonical/commands/user/overnight.md`，决定是否部署（若部署，claude/opencode 两侧都进 `commands`）。

**Acceptance Criteria:**
- [ ] `harness build` 产出 `build/{opencode,claude}/commands/user-overnight.md`（opencode）/ `commands/user/overnight.md`（claude）
- [ ] opencode 侧命令名为 `/user-overnight`；claude 侧 `/user:overnight`
- [ ] `$ARGUMENTS` 与工具白名单在两侧**实测**（⚠️ opencode 的 command 是否支持 `$ARGUMENTS` 未知，须先验）

### R2: `daily-routine` → 命令 + 模板（含 opencode 可达性）

**Requirement:** `canonical/commands/user/daily-routine.md` 承载入口与编排；两份 spawn prompt 移到 `canonical/templates/daily-routine-reconciler.md` / `daily-routine-cleanup.md`；`daily-routine` skill 目录删除；正文里的 `/log`、`weekly-report` 改为渲染区可投影的命令引用。

**Acceptance Criteria:**
- [ ] `/user:daily-routine` 在 claude 侧可调，`/user-daily-routine` 在 opencode 侧可调
- [ ] 正文不含 `disable-model-invocation`；仓库内 grep 该字段仅剩 `overnight.md`（若其仍需人调）或 0
- [ ] 两份 prompt 统一用 `{{ref:...}}`（不再混用 `{{home}}`）
- [ ] 旧 `skills/daily-routine/` 在 live 侧被 `--park-orphans` 收走

### R3: `weekly-report` / `probe-models` / `workspace-manager` → 命令

**Requirement:** 三个动作型内容转 `commands/user/`；`probe-models.mjs` 移到 `canonical/scripts/`（已部署）；`workspace-manager` 拆成 `workspace-check` / `workspace-backup` / `workspace-clean` / `workspace-archive`（破坏性动作各自独立入口，确认门槛不共享）。

**Acceptance Criteria:**
- [ ] 每个命令在两侧都有入口，`harness diff` 无 orphan
- [ ] `workspace-manager` 的备份配方不再依赖 `$WORKSPACE` 环境变量（见 R5）
- [ ] `manifest.yaml` 的 skills 清单与实际目录数一致

### R4: 文档与引用同步

**Requirement:** `DESIGN.md`（skills 清单、§3.2/§3.4 矩阵）、两个 `adapter.yaml` 的 `skills:`、memory 里指向被转换项的引用（`session-protocol` → `/log`、`subagents.md` → `daily-routine`、`entry.md` → Tier-2 三项）一并更新；`tests/fixtures/opencode-harness-audit.md` 追加历史条目。

**Acceptance Criteria:**
- [ ] `doctor` 8/8，`pytest` 全绿
- [ ] 仓库内不存在指向已删 skill 的引用

### R5: 顺带修的现有缺陷（与本审计同源）

**Observation:** live `skills/workspace-manager/SKILL.md:72` 写 `WORKSPACE="${WORKSPACE:?set WORKSPACE (env-injected per adapter)}"`。2026-11-03 已 park 掉 `plugins/env.js`，opencode 的 shell 不再有 `WORKSPACE` → 这条配方在 opencode 侧直接报错退出。Claude 侧靠 `settings.json` 的 env 块还能跑。

**Requirement:** 改用烘焙路径（`{{env:WORKSPACE}}` 已投影），删掉对环境变量的硬依赖；同时清理 `auto-session-log.sh` 注释里的旧描述（其实现已有烘焙默认值，仅注释残留）。

**Acceptance Criteria:**
- [ ] live 全量扫描 `\$WORKSPACE` / `\$\{WORKSPACE` 只剩 shell 变量赋值与带默认值的写法
- [ ] 两侧实际跑一次 backup 配方，均成功

---

## Open Questions

| # | Question | Status | Resolution |
|---|----------|--------|------------|
| Q1 | opencode 的 command 是否支持 `$ARGUMENTS` / 工具白名单？ | OPEN | 先在 `overnight` 上实测；不支持则把参数写成正文 instruct（"用户会带一段任务描述"） |
| Q2 | opencode 里 command 能否被模型调用（等价 Claude 的 SlashCommand）？ | OPEN | 决定"转 command 后是否彻底失去自动触发"；影响 R3 的取舍 |
| Q3 | `company-git` 值不值得转？ | OPEN | 只在"想统一入口"时做，收益小 |
| Q4 | `workspace-manager` 拆 4 个命令会不会命令面过宽（现 16 → 20+）？ | OPEN | 备选：单命令 `/user:workspace <subcommand>`，靠 `argument-hint` 约束 |

---

## Dependencies

| Dependency | Type | Status | Impact if Unmet |
|------------|------|--------|-----------------|
| opencode command 语义（Q1/Q2）实测 | Required | Pending | 决定 R1/R3 的实现形态 |
| `harness build` 的 command 渲染（flat + frontmatter allow） | Required | Complete | — |

---

## Risks

| Risk | Likelihood | Impact | Mitigation |
|------|------------|--------|------------|
| `log`/`todo` 被误转，失去"自然语言触发" | Medium | High | 判据 Q3；本 spec 明确列为"保持 skill" |
| opencode 侧失去自动触发后，体验变差 | Medium | Medium | 只转"副作用/参数/入口"型；三项 fallback 协议不动 |
| 转换期间两条路径并存，出现双份真相 | Medium | Medium | 每个 R 一个 commit，删旧文件与加新文件同一 commit |
| live 侧残留旧 skill 目录 | Low | Low | `deploy --park-orphans`（已具备该能力） |
| 引用漏改（memory/DESIGN/audit） | Medium | Low | R4 的验收项：全仓 grep |

---

## Delivery Phases

| Phase | Scope | Deliverables |
|-------|-------|--------------|
| Phase 0 | R5（env 依赖 bug） | 一个修 bug 的 commit，独立于结构调整 |
| Phase 1 | R1 + R2（overnight、daily-routine）+ Q1/Q2 实测结论 | 命令 + 模板 + 删除旧 skill |
| Phase 2 | R3（三个动作型 skill） | 命令拆分 + probe-models.mjs 归位 |
| Phase 3 | R4 | 文档、adapter、memory、audit 同步 |

---

## Execution Result (2026-11-05)

- ✅ `overnight`：已从 skill 迁移到 `canonical/commands/user/overnight.md`
- ✅ `probe-models`：已从 skill 迁移到 `canonical/commands/user/probe-models.md`
  - 脚本已迁到 `canonical/scripts/probe-models.mjs`
  - adapters 已把该脚本加入 scripts 部署列表
- ✅ `workspace-manager`：已拆分为 4 个命令
  - `workspace-check` / `workspace-backup` / `workspace-clean` / `workspace-archive`
- ✅ `company-git`：已从 skill 迁移到 `canonical/commands/user/company-git.md`
- ✅ adapters skills 列表已收敛为 5 个协议/知识型 skill：
  - `investigation-protocol` / `log` / `subagent-delegation` / `todo` / `workflow-discipline`
- ✅ 测试与构建同步更新（`build` / `doctor` / `pytest`）

不在本仓执行范围（按用户决策）：

- `daily-routine` / `weekly-report` 已迁移到 workspace 仓，不再作为本仓 command/skill 保留。

---

*需要 Spec Approval（Engineer 主审 + Architect/Researcher 之一）。
本次审计依据：2026-11-04 对 `disable-model-invocation` 的对照实验（opencode v2.2.5）、
`canonical/skills/` 全量阅读、`adapters/*/adapter.yaml` 的 skills 清单、live 侧 139 个文件的扫描。*
