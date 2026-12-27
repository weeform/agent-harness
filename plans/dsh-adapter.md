# DSH（DeepSeek Harness）适配器方案

**Status:** Deployed（T1–T3 + T5 已完成并部署到 `~/.dsh`；T0 只剩 `/name` 交互与子代理运行侧，T4 独立立项，T6 文档待办）
**Created:** 2026-11-30
**Classification:** Level 3（新 adapter + 引擎投影 + 跨 agent 内容）
**DSH 版本:** 0.2.2-rc.5（Desktop，`DSH_PROFILE=desktop`，profile 目录 `~/.dsh/profiles/desktop`）
**依据:** 本机安装包（`$DSH_INSTALL_DIR`，`app.asar` 内）的 `docs/`、各包 `README.md` 与 `dsh-web-app/presets/*.patch.yml`；以及本仓现有引擎（`bin/harness/`）与 canonical 内容实测数据。

**已拍板的决策（2026-11-30）**

1. commands 走 **A：user-invocable skill 投影**（接受语义降级，纯 copy 部署）。
2. agents 走 **A：role-skill 投影**（`role-<id>`，model-only，`/` 菜单不可见）。
3. 3 个大命令拆分（C7）**独立立项**，不在本次适配内。
4. `manifest.agents.dsh.enabled: true`，但首次部署只显式 `--agent dsh` 验收。


---

## 0. 结论（TL;DR）

**可行，且不需要新机制**：DSH 的内容面只有两个真实入口 —— 用户级 `AGENTS.md` 和文件系统 skills。把现有四轴映射过去即可，其中两轴（memory/entry、skills）是纯配置，另两轴（commands、agents）需要**投影**，因为 DSH 没有 markdown 命令、也没有 markdown agent 定义。

| 轴 | DSH 落点 | 改动量 |
|---|---|---|
| principles + Tier-1 memory | 合成 `~/.dsh/AGENTS.md`（flat，27 KB ≪ 64 KiB/chain） | adapter 配置，复用 `flat-agents-md` |
| skills（5） | `~/.dsh/skills/<name>/SKILL.md`（rank 400） | adapter 配置，frontmatter 已兼容 |
| commands（23） | **投影为 user-invocable skills**：`skills/<id>/SKILL.md`，`/commit` 直接可用 | 引擎 1 个投影 + 命名空间投影 |
| agents（4 角色） | **投影为 model-only 角色 skill**：`skills/role-<id>/SKILL.md` | 引擎 1 个投影（可先不做） |
| support / scripts | 随 build 拷贝，供 `{{ref:}}` 解析 | adapter 配置（`commit-lane.py` 是 Tier-1 依赖，必须有） |
| settings / MCP / hooks | DSH 归 profile patch / mcp-manager / 实验性 hooks 桥 | **本期不做**（沿用 codex 先例） |

三条必须写进设计文档的硬约束：

1. **内容可见性由 preset 决定**：`agent-instructions` 与 `skill-filesystem` 是 preset 行；shipped `standard`/`ptc` 挂了，`minimal` 没挂 —— 选 minimal 的会话既读不到 AGENTS.md 也读不到我们的 skills。适配目标是 standard/ptc。
2. **命令没有文件机制**：DSH 的 slash command 是插件注册的 JS handler（`ctx.commands`），不走模型消息。我们要的"prompt 模板"只能落在 user-invocable skill 上（`/` 菜单 + `/name` 加载正文），语义有降级（见 §2.2）。
3. **大正文只在压缩压力下被截**：standard preset 的 tool-result pruner 默认 `thresholdChars 8192`（head 4096 / tail 1024），只在压缩触发时生效。`learn-repo`（83 KB）/`find-my-bugs`（54 KB）/`review-pr`（36 KB）能加载，但一次调用就是 20K+ tokens，且压力下中段会被剪掉 —— 建议后续拆成"skill 正文 + 按需读的 references"。

---

## 1. 调研结论（证据）

### 1.1 配置与内容入口

| 项 | DSH 事实 | 证据 |
|---|---|---|
| 用户级指令 | 先 `$DSH_HOME/AGENTS.md`，再 `<agentsHome>/AGENTS.md`（即 `~/.agents/AGENTS.md`），组成 user-global chain；项目链从 `.git` 根到 cwd，候选 `AGENTS.md`/`CLAUDE.md`（+`*.local.md`） | `packages/context/agent-instructions/README.md`；`docs/config-catalog.md` |
| 指令预算 | `dsh-base` 每 chain `maxBytes: 65536`；`maxSourceBytes` 1 MiB；超预算先丢整个较宽文件、再截断最具体文件 | 同上；`dsh-web-app/presets/standard.patch.yml` |
| 不解释的东西 | 没有 `@import`、没有 `.claude/rules/`、不做变量插值；symbolic link 会被跟随 | `agent-instructions` README「Known Limitations」 |
| skills 根 | 项目 `<root>/.dsh/skills`(100) → 项目 `<root>/.agents/skills`(200) → `customSkillDirs`(300) → **`~/.dsh/skills`(400)** → `~/.agents/skills`(500) → `bundledSkillDir`(600) | `docs/subsystems/skills.md`；`dsh-skill-filesystem/README.md` |
| skill 形态 | 目录包 `<name>/SKILL.md` 或平铺 `<name>.md`；name 必须 kebab-case；frontmatter 必填 `name`/`description`，可选 `whenToUse`/`metadata`/`disable-model-invocation`/`user-invocable`；不递归发现嵌套 `**/SKILL.md` | 同上 |
| 人命令（slash） | `ctx.commands.register({name, description, handler})`，UI 直接执行、不产生模型消息；markdown 文件不是命令 | `docs/subsystems/commands.md` |
| skill 的 slash 入口 | `ui-skill` 把 user-invocable skills 喂进 `/` 菜单；`/name` 与手输同一路径加载正文；**同名 host command 优先** | `packages/client/ui-skill/README.md` |
| agent 定义 | agent preset = `@deepseek-ai/dsh-agent-preset` 的 Cordis 插件组合（`config.id` + `plugins` 列表），由 bundle patch 声明、按 session 选择；旧的 `$DSH_HOME/.agent-presets/<id>/` 目录已不再读取 | `preset/agent-preset/README.md`；`dsh-doc/references/compositions.md` |
| 子代理 | `subagent` 工具参数只有 `cwd`/`description`/`name`/`prompt`；`agentPreset` 只在 spawn 后端 API 上，模型工具不暴露 | `docs/tool-catalog.md`（`dsh-tool-subagent`）；`dsh-subagent-spawn-in-process/README.md` |
| persona | `dsh-persona.config.prefix` 是**配置里的字符串**，不是文件 | `preset/persona/README.md` |
| 凭据 / env | 凭据优先级：`~/.dsh/.credentials.yaml` > 启动环境 > 项目 `.env` > `~/.dsh/.env`；凭据文件不会注入进程环境 | `dsh-credentials-local/README.md` |
| 会话日志 | `~/.dsh/sessions/`（JSONL，按 session id）；`~/.dsh/storages/` | 本机目录 + `docs/subsystems/persistence.md` |

### 1.2 逐轴对照

| 本仓 | DSH | 结论 |
|---|---|---|
| `canonical/principles/entry.md` + Tier-1 memory | 用户级 AGENTS.md（user-role durable message，非 system prompt） | 复用 `flat-agents-md`；当前 opencode 产物 27,470 B，仅占 64 KiB 预算 42% |
| `canonical/skills/`（5） | `~/.dsh/skills/<name>/SKILL.md` | **零内容改动**；name/description 已合规；`{{env:}}`/`{{ref:}}`/`{{home}}` 仍在 build 期投影，因为部署是拷贝 |
| `canonical/commands/`（23） | 无 markdown 命令 → user-invocable skills | 需投影；见 §2.2 语义降级 |
| `canonical/agents/`（4） | preset（插件组合）或 skill | 需选型；见 §6 |
| `canonical/{templates,patterns,schemas,reference}` | 不原生读，仅作 `{{ref:}}` 目标 | 照旧拷贝 |
| `canonical/scripts/` | 同上；`commit-lane.py` 被 Tier-1 memory 引用 | 必须部署（否则 build 直接失败：引用目标不存在） |
| settings / 网关 | `~/.dsh/profiles/<profile>/cordis.patch.yml`（模型、provider、UI） | 不做（codex 先例：stage-1 只做 content axis） |
| MCP | `mcp-manager`（配置型 bundle） | 不做（本仓无 MCP 源内容） |
| hooks | 无 SessionEnd；`dsh-experimental-claude-code-mods` / `dsh-hooks-claude-code` 是实验桥 | 不做；`auto-session-log.sh` 暂时无人调用 |

---

## 2. 关键差异与设计后果

### 2.1 preset 决定可见性
同一台机器，选 `minimal` preset 的会话看不到我们的 AGENTS.md/skills。**这是 DSH 的模型，不是缺陷**：适配器文档必须写明"目标 preset = standard/ptc"，`doctor`/README 不再声称"部署到 agent 目录即全局生效"。

### 2.2 命令 → skill 的语义降级
`/commit` 在 DSH 里的真实行为是：**把 skill 正文作为指令加载进当前会话，然后继续对话**，不是 Claude 那种"展开一个 prompt 立即执行"。因此：
- 没有 `allowed-tools` 约束（skill 不限制工具）→ 投影时丢弃；
- 没有 `argument-hint`/参数语法 → 丢弃，参数靠用户在同一句里说（`/learn-repo quick` 的尾参行为待 T0 验证）；
- 没有 `disable-model-invocation` 之外的可调用性控制 → 正好对应本仓 `model-invocable` 轴（20 个 user-only、3 个可被模型调用），映射关系与 claude adapter 相同；
- 同名 host command（`/compact`、`/model`、`/permission`、`/goal`、`/feedback`、`/export`…）优先于 skill → adapter 维护 `commands.reserved` 并让 doctor 守。

### 2.3 agent 角色卡无处安放
preset 是插件组合（每角色要重抄 ~50 行 capability 列表），且 subagent 工具不接受 preset/role 参数；persona 只能是配置字符串。于是"4 个角色 agent"只能降级为**角色 skill**（模型可见、`/` 菜单不可见），由父 agent 在 spawn 提示里让子 agent 先 `skill({name:'role-engineer'})`；或干脆只保留 memory 里的角色表。三条路线的取舍见 §6。

### 2.4 其他硬事实
- **名字**：skill name 强制 kebab-case（现有 skill/command id 全部合规）；命令的 `user:` 命名空间必须去掉（`/user:commit` → `/commit`），引擎要加"裸名投影"。
- **项目根优先**：项目内 `.dsh/skills`/`.agents/skills`（rank 100/200）会覆盖用户级同名 skill —— 属于合理语义，文档记录即可。
- **压缩期剪中段**：如 §0-3。首次加载不剪，压力下剪，且原文留在 session log。
- **AGENTS.md 是 user 角色**：权限低于 system/developer/用户直接指令，比项目链"更宽"（项目更具体者优先）——与本仓 entry.md 的优先级链表述兼容，但措辞上不能再说"注入系统提示"。
- **没有 `~/.dsh/commands` 之类目录**：不要为 DSH 造一个不存在的入口。

---

## 3. 目标形态

### 3.1 build 树

```text
build/dsh/
├── AGENTS.md                          # entry + 11 个 Tier-1（flat 合成，~27 KB）
├── skills/
│   ├── investigation-protocol/SKILL.md    # canonical 5 个：逐字拷贝（含资源）
│   ├── log/  todo/  workflow-discipline/  subagent-delegation/
│   ├── commit/SKILL.md                    # 23 个命令 → user-invocable skill（NEW 投影）
│   ├── learn-repo/  review-pr/  …         # 其余 22 个
│   └── role-engineer/SKILL.md             # 4 个角色卡 → model-only skill（NEW 投影，可选）
├── memory/*.md                        # 17 个 Tier-2（按需读；Tier-1 已内联）
├── scripts/                           # commit-lane.py / validate_pr_comments.py / probe-models.mjs
├── templates/  patterns/  schemas/  reference/
└── （无 commands/、无 agents/：两者都已投影进 skills/）
```

### 3.2 `adapters/dsh/adapter.yaml` 草案

```yaml
id: dsh
name: DeepSeek Harness
enabled: true
detect: { cmd: "dsh --version" }     # 引擎不消费该字段（与 claude/codex 一致，仅文档）

home_dir: "~/.dsh"                   # build/dsh/<rel> → ~/.dsh/<rel>（copy）
ignore_orphans: ["skills/.system"]   # DSH 运行时自管目录，永不清理

support: [templates, patterns, schemas, reference]
scripts: [commit-lane.py, validate_pr_comments.py, probe-models.mjs, context-usage.py, auto-session-log.sh]
skills: [investigation-protocol, log, subagent-delegation, todo, workflow-discipline]

targets:
  - { src: build/dsh/, dest: "~/.dsh/", mode: copy,
      entries: [AGENTS.md, memory, skills, scripts, templates, patterns, schemas, reference] }

entry:
  renderer: flat-agents-md           # 无 @import：直接内联 Tier-1（同 opencode/codex）
  dest: "~/.dsh/AGENTS.md"

commands:
  projection: skill                  # NEW: commands/<rel> → skills/<id>/SKILL.md
  ref_style: bare                    # NEW: canonical `user:<id>` → `/id`（不保留命名空间）
  syntax: "/{id}"
  reserved: [compact, model, permission, goal, feedback, export, plan]   # host command 优先
  frontmatter:
    allow: [description]             # allowed-tools / argument-hint 在 DSH 无对应物
    add: { "user-invocable": "true" }                     # NEW: 有序注入
    transform: { model-invocable: disable-model-invocation }  # 布尔反转，与 claude 同构

agents:                              # 可选轴；不做时整段删掉，canonical/agents 不部署
  projection: role-skill             # NEW: agents/<id>.md → skills/role-<id>/SKILL.md
  name_prefix: "role-"
  frontmatter:
    allow: [description]
    add: { "user-invocable": "false" }
```

### 3.3 `manifest.yaml`

```yaml
agents:
  dsh:
    enabled: true
    adapter: adapters/dsh/adapter.yaml

build:
  dsh_agents_md: build/dsh/AGENTS.md
  dsh_command_skills: build/dsh/skills/     # 命令投影产物（与 skills 同目录）
```

---

## 4. 引擎改动清单（`bin/harness/`）

| # | 改动 | 位置 | 量级 |
|---|---|---|---|
| E1 | `commands.projection: skill`：命令渲染到 `skills/<id>/SKILL.md`，`command_rel` 按投影生成 rel，`ref_map` 同步（`commands/<rel>` → `skills/<id>/SKILL.md`） | `renderer.py`（`command_rel`/`ref_map_for`/`build_tree`） | ~30 行 |
| E2 | `commands.ref_style: bare`：`/user:<id>` → `/<id>`（去掉命名空间，而非替换分隔符） | `shell.py`（`command_ref` 绑定） | ~5 行 |
| E3 | frontmatter `add`（有序注入 `name`/`user-invocable` 等常量键），并让"渲染成 skill"的命令/角色带上 `name` | `shell.py`（`FrontmatterPolicy`）+ 新 `render_command_skill` | ~25 行 |
| E4 | `agents.projection: role-skill`：正文进 body、canonical `name/description` 进 frontmatter、`model/tools` 丢弃（同 toml 分支的取舍） | `renderer.py` + `shell.py` | ~25 行 |
| E5 | doctor 的 "skill references are declared" 把投影产生的角色 skill 纳入白名单（否则 memory 里写 `role-engineer` 会被误判） | `doctor.py` | ~10 行 |
| E6 | 测试：新增 `tests/test_dsh_adapter.py`（树形状、refs 全解析、`/id` 投影、无 `commands/` 目录、AGENTS.md 大小）；不改现有 3-agent 断言 | `tests/` | 1 个文件 |

设计原则不变：**agent 差异只进 adapter 数据，`if agent == "dsh"` 不进引擎**（E1–E4 都是数据驱动的投影开关）。

---

## 5. 内容适配清单

| # | 文件 | 改动 | 为什么 |
|---|---|---|---|
| C1 | `canonical/principles/entry.md` | 加 `<!-- agent:dsh -->`：① memory 布局行（Tier-1 内联，无 `@import`）；② Web Search 链（`web_search` / `web_fetch`，无 `WebFetch`/MCP 细节） | 两处现有 block 只覆盖 claude/opencode/codex |
| C2 | `canonical/principles/memory/subagents.md` | 加 dsh block：用 `subagent` 工具（`name`/`description`/`prompt`/`cwd`），**没有 `subagent_type`**；角色靠"子 agent 先加载 `role-<id>` skill" | 现有三个 block 都是别的 agent 的 spawn 语法 |
| C3 | `canonical/agents/researcher.md` | 加 dsh web fallback block（`web_search`/`web_fetch`） | 角色 skill 里同一段 fallback |
| C4 | `canonical/commands/user/check-context.md` | 加 dsh block：无本地测量路径，定性报告（同 codex 措辞） | `context-usage.py` 是 opencode API 专用 |
| C5 | `canonical/commands/user/probe-models.md` | 加 dsh block：DSH 模型来自 provider/settings，`list_subagent_models` 只查路由，不做本地探测 | 命令正文全是 opencode 机制 |
| C6 | `learn-repo.md`(8 处) / `find-my-bugs.md`(5) / `review-pr.md`(1) / `consult.md`(1) | 把 `subagent_type: …` / `Agent(...)` 的 spawn 片段包进 `<!-- agent:dsh -->` 变体（`subagent` + role skill） | 这些命令把 Claude Agent-tool 语法硬编码给了所有 agent（既有债，DSH 会把它放大） |
| C7 | 同上 3 个大命令（83/54/36 KB） | **可选、建议单独立项**：拆成"短 skill 正文 + 按需读的 references"（本仓已有 `reference/learn-repo-*`、`templates/learn-repo-*` 可承接） | 一次调用 20K+ tokens，压力下中段被剪 |
| C8 | 备注项 | `review-pr`/`find-my-bugs` 里有 `cygpath -w` 等 git-bash 惯用写法；DSH Desktop 默认 pwsh → 与 DSH 无关的既有可移植性问题，记入 docs 不本期修 | 避免误记到 DSH 账上 |

C6/C7 是内容改动，按本仓规矩走 `review-harness`；C1–C5 是"补一个 agent 分支"的常规改动。

---

## 6. 备选方案与取舍

### 6.1 commands 投影
| 方案 | 做法 | 取舍 |
|---|---|---|
| **A. user-invocable skill（推荐）** | 渲染成 `skills/<id>/SKILL.md` | 纯文件、随 copy 部署、零插件；语义降级（无参数/无 allowed-tools/非直接执行） |
| B. DSH 插件 bundle | 写一个小插件：读命令目录、`ctx.commands.register` 每条的 handler | 语义最接近 Claude 命令，但要 `plugin_manager install_bundle`（Full access + 审批），且把内容仓库变成"要装插件"，和现有 copy-deploy 模型冲突 |
| C. 不部署命令 | 只保留 skills | 丢 23 个入口，不可接受 |

### 6.2 agents 投影
| 方案 | 做法 | 取手 |
|---|---|---|
| **A. 角色 skill（推荐）** | `agents/*.md` → `skills/role-<id>/SKILL.md`，model-only | 内容单一出处、随部署生效；每次 spawn 多一次 `skill` 调用 |
| B. 只留 prose | 角色信息仅留在 `memory/subagents.md` 的表格 | 零改动；角色卡的 "Signature Behaviors/Anti-Patterns" 丢失 |
| C. preset bundle | 每角色一个 preset（persona+capabilities），写进 profile patch | 最 DSH 原生，但需要新的 "settings/merge" 轴 + bundle 安装，且每角色重抄 ~50 行能力清单 |

### 6.3 home_dir
`~/.dsh`（推荐）vs `~/.agents`（DSH 也读 `<agentsHome>/AGENTS.md` 与 `~/.agents/skills`）。选 `~/.dsh`：与本仓"每 agent 一个 home"一致；`~/.agents` 目前不存在，且跨 agent 共享根更适合将来自动发现，不是现在。

### 6.4 不做 settings 轴
DSH 的模型/provider/UI 归 `~/.dsh/profiles/<profile>/cordis.patch.yml`，是**合并**而不是拷贝，且用户/插件管理器会写同一文件。现有新 CLI 的 settings 轴本来就是 `unsupported`（D6/M8），claude 变体也还没接。结论：stage-1 与 codex 一样只做 content axis，文档写明"模型选择在 DSH 设置里"。

---

## 7. 任务分解

> 状态（2026-11-30）：T1/T2/T3 已实现并验证（见 §11 实施记录）；T0 需要一次 GUI 新会话，T4 按决策独立立项，T5/T6 待办。

### T0 — Spike（live 验证，需写入 `~/.dsh`，待用户配合）
- **动作**：放一个 `SPIKE-MARKER` 的 `~/.dsh/AGENTS.md` + `~/.dsh/skills/spike-dsh/SKILL.md`，在 standard preset 新会话里验证，然后清理。
- **要回答的问题**：① 新会话首条 `user/message`（`source.kind == agent-instructions`）里是否有 marker；② `/` 菜单是否列出该 skill、`/spike-dsh` 是否加载正文；③ `/spike-dsh extra-arg` 的尾参去向；④ 8 KB 以上 skill 在压力前的完整可见性；⑤ 子代理会话能否 `skill({name:…})`。
- **接受**：五条结论写入本文档 §8；`~/.dsh` 无残留（marker 文件已删）。

### T1 — adapter + 引擎投影（已完成 2026-11-30）
- **动作**：E1–E4 + `adapters/dsh/adapter.yaml` + `manifest.yaml`。
- **接受**：`harness build` 产出 §3.1 树（32 个 skill 目录、无 `commands/`、无 `agents/`）；全部 `{{ref:}}` 可解析；`pytest` 228 passed / 1 skipped（含 7 个新增 dsh 测试）；claude/opencode/codex 产物除 `consult.md` 条件块带来的等价渲染外无变化（已逐文件核对，最终 build 只重写 dsh + consult）。

### T2 — 内容条件块（已完成 2026-11-30）
- **动作**：C1–C5。
- **接受**：`harness doctor` 10 项全绿；dsh 产物含 `web_search`/`web_fetch` 链、`~/.dsh` 路径、无别的 agent 根路径；其他 agent 产物不受影响。

### T3 — 命令 spawn 语法（已完成 2026-11-30，采用更轻的做法）
- **动作**：没有逐处包 15 个片段，改为：① `memory/subagents.md` 加 dsh 翻译规则（Tier-1 常驻）；② `learn-repo`/`find-my-bugs`/`review-pr`/`consult` 各加一个 dsh 说明块，把 `subagent_type` / `Agent(...)` 映射为 `subagent` + `role-<id>`。
- **理由**：逐处包块要么复制三份（parser 不支持多 agent 标记），要么改动其他 agent 的渲染（实测会在 `consult.md` 引入列表空行漂移）。单条翻译规则 + 局部提示达到同样效果且零回归。
- **接受**：dsh 产物中 `subagent_type` 只出现在"忽略它"的说明里；其他 agent 产物字节不变。

### T4 — 大命令拆分（C7，独立立项）
- **动作**：`learn-repo`/`find-my-bugs`（`review-pr` 视情况）拆为短正文 + references。
- **接受**：被 `/name` 加载的正文 ≤ ~8 KB；拆分后的 references 通过 `{{ref:}}` 指向已部署文件；内容无丢失（逐段映射表进 plan）。

### T5 — 部署与验收
- **动作**：`build` → `diff` → `deploy --agent dsh --apply --record` → 新 DSH 会话走 §8 清单。
- **接受**：`status --agent dsh` 全 `noop`；`diff --agent dsh` 空；ledger 记录 schema 2；evidence 记入 `records/`。

### T6 — 文档
- **动作**：DESIGN.md §2（adapters 列表/目录树）、§3（兼容矩阵加 DSH 列 + 三条硬约束）、§4（共享策略）、§7（阶段）、§8（开放项）；根 `AGENTS.md` 的 Agent Setup 表若提 agent 列表则同步。
- **接受**：文档只描述已验证事实；未验证项标 "unverified / T0 待验"。

---

## 8. 验收清单（live）

```bash
python bin/harness/cli.py doctor
python bin/harness/cli.py build --agent dsh
python bin/harness/cli.py diff --agent dsh
python bin/harness/cli.py deploy --agent dsh --dry-run
python -m pytest -q
```

新 DSH 会话（standard preset）：

- [ ] 首条指令消息含 `Instructions from: ~/.dsh/AGENTS.md`，且 Tier-1 模块在正文内（不是"见某文件"）
- [ ] `AGENTS.md` 字节数 < 65536（当前 27,470 B）
- [ ] `/` 菜单出现 23 个命令 + 5 个 skill；`/commit` 加载正文并进入正常对话
- [ ] host 命令（`/compact`、`/model`…）未被我们的 skill 抢名
- [ ] 模型 `skill` 目录 = 5 skills + `check-context`/`consult`/`recover` +（若做 T-A）4 个 `role-*`
- [ ] `skill({name:'log'})` 返回完整正文，路径 `~/.dsh/skills/log/SKILL.md`
- [ ] 命令正文里的 `~/ .dsh/scripts/commit-lane.py` 可执行
- [ ] 子代理：提示"先加载 `role-engineer` skill"，子代理能查到并加载
- [ ] `harness status --agent dsh` 无 drift

---

## 9. 风险 / 开放问题

| # | 风险 | 影响 | 处置 |
|---|---|---|---|
| R1 | preset 未挂 `agent-instructions`/`skill-filesystem`（如 minimal） | 内容全不可见 | 文档写明目标 preset；`doctor` 无法探测（属运行时选择），列为已知边界 |
| R2 | `/name` 尾参行为未验证 | `/learn-repo quick` 可能把 `quick` 当普通文本 | T0 验证；若不可用，命令正文改成"先问用户模式"或 skill 内自带模式判定 |
| R3 | 大正文在压缩时被剪中段 | 长命令指令残缺 | T4 拆分；短期接受（原文在 session log，且非首次加载即剪） |
| R4 | 与 host command 撞名 | 我们的 skill 失效且静默 | `commands.reserved` + doctor 守卫（已有机制） |
| R5 | 项目级同名 skill 覆盖用户级 | 行为随仓库变化 | 合理语义，文档说明；不设"项目级不可覆盖" |
| R6 | DSH 升级改动 skill frontmatter key / preset 包名 | 适配面漂移 | 文档钉版本 0.2.2-rc.5；升级时按 `dsh-doc` 的 upgrading 流程复核两个 key 与 skills 根 |
| R7 | `DSH_HOME` 被改写（环境变量） | 部署落点与运行读取点不一致 | `home_dir` 用 `~/.dsh`；如真出现设备分歧，走 `state/vars.local.yaml` 覆盖（本仓既有机制） |
| R8 | `~/.dsh` 下 DSH 自管内容被误清 | 损坏运行时状态 | 只部署 `entries` 白名单；`skills/.system` 进 `ignore_orphans`；从不 `park-orphans` 未经 diff 预览 |

**决策结果（2026-11-30，已按此实现）**

1. commands：**A**（skill 投影）。
2. agents：**A**（role skill，`role-<id>`，model-only）。
3. C7：**独立计划**，本次未做。
4. DSH：**已进默认集**（`enabled: true`），首次部署仍只显式 `--agent dsh` 验收。

---

## 10. 不在本期

- settings/模型/provider 轴（profile patch 合并）
- MCP（`mcp-manager` 配置型 bundle）
- hooks（`auto-session-log.sh` 的 SessionEnd 等价物；实验性 claude-code-mods 桥）
- 项目级配置（`.dsh/skills`、workspace 内 AGENTS.md）
- memory 写侧（`cfg mem` 等价物）；DSH 无自动 memory，仍以 AGENTS.md 为人写单一出处

---

## 11. 实施记录（2026-11-30）

### 改动文件

| 文件 | 改动 |
|---|---|
| `adapters/dsh/adapter.yaml` | 新增；`home_dir: ~/.dsh`、`flat-agents-md`、`commands.projection: skill`、`ref_style: bare`、`agents.projection: role-skill`、`reserved` host 命令表、entries 白名单、`ignore_orphans: [skills/.system]` |
| `manifest.yaml` | `agents.dsh`（enabled）+ `build.dsh_*` 文档行 |
| `bin/harness/shell.py` | `FrontmatterPolicy.add`（有序常量注入）；`render_named_skill`（命令/角色 → skill 正文）；`_optional_policy`（`agents.frontmatter`）；`_command_id` + `commands.ref_style: bare` |
| `bin/harness/renderer.py` | `commands.projection: skill`、`agents.projection: role-skill`、`command_rel`/`role_skill_name`、ref_map 增加 agents 映射、`_emit` 重复产物守卫 |
| `bin/harness/doctor.py` | "skill references are declared" 把投影出的 `role-*` 纳入已声明集合 |
| `tests/test_dsh_adapter.py` | 新增 7 个契约测试（树形状、指令预算、命令/角色 frontmatter、`/id` 投影、路径可解析、投影辅助函数与碰撞守卫） |
| `canonical/principles/entry.md` | dsh 块 ×2（memory 布局、`web_search`/`web_fetch` 链） |
| `canonical/principles/memory/subagents.md` | dsh 块：`subagent` 工具 + `role-<id>` 加载 + `subagent_type` 翻译规则 |
| `canonical/agents/researcher.md` | dsh web fallback 块 |
| `canonical/commands/user/check-context.md` | dsh：无本地测量路径，定性报告 |
| `canonical/commands/user/probe-models.md` | dsh：OpenCode-only，不跑探测 |
| `canonical/commands/user/{learn-repo,find-my-bugs,review-pr,consult}.md` | dsh spawn 翻译说明块 |

### 验证

- `python bin/harness/cli.py build`：296 个产物；`build/dsh` 73 个文件、32 个 skill 目录（5 canonical + 23 命令 + 4 角色）、无 `commands/`、无 `agents/`；`AGENTS.md` 26,613 B（预算 65,536）。
- 模型可见目录 = 5 skills + `check-context`/`consult`/`recover` + 4 个 `role-*`；`/` 菜单 = 5 skills + 23 命令，`role-*` 不可见。
- `python bin/harness/cli.py doctor`：10 项全绿（含 artifact refs、skill 声明、device area）。
- `python -m pytest`：**228 passed / 1 skipped**（原 221 + 新增 7）。Windows 沙箱下 pytest 的 0700 临时目录会被拒，需在完全访问下跑；`tmp/`、`.tmp_pytest*` 用 `--ignore` 排除（历史遗留目录属另一沙箱用户）。
- 其他三个 agent 的产物保持不变：dsh 条件块被剔除、空行折叠后与原渲染字节一致（复核测 223/223 产物相同）。

### 尚未验证（需 T0 / T5）

- `/name` 尾参（`/learn-repo quick`）在 DSH 里的去向；
- 子代理能否加载 `role-*`（依赖 child 继承 preset 的 `skill-filesystem`，文档推断，未实测）；
- 压缩压力下大 skill 正文的中段截断行为。

### T5 部署记录（2026-11-30）

```text
diff --agent dsh (部署前)   {'missing': 73}
deploy --agent dsh --dry-run would change: 73 | asked: 0
deploy --agent dsh --apply --record   → 73 个目标写入 ~/.dsh
diff --agent dsh            {'same': 73}
status --agent dsh          {'noop': 73}
```

- live 新增：`AGENTS.md`、`memory/`(17)、`skills/`(32 个 skill)、`scripts/`(3)、`templates/`、`patterns/`、`schemas/`、`reference/`；
  `profiles/`、`sessions/`、`storages/`、`dsh-runtimes/`、`.credentials.yaml`、`.anonymous-user-id` 未触碰。
- ledger 记录 73 条（`kind: copy` + sha + source），schema 2 同时含 claude/codex/opencode/dsh。
- **live 内证（本次会话直接观察到）**：`~/.dsh/AGENTS.md` 的 user-global 块已被注入本会话
  （T0-① 通过），会话 skill 目录出现 `role-architect/role-engineer/role-pm/role-researcher` 与
  `check-context`/`consult`/`recover`（T0-⑤ 的目录侧通过），未出现 23 个 user-only 命令（可调用性轴正确）。
- 仍未验证：`/name` 的实际加载与尾参（T0-②③）、子代理加载 role skill（T0-⑤ 运行侧）、
  压缩截断（T0-④）。
