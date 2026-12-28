# DESIGN — Agent 通用配置仓库方案

[中文原版（权威）](DESIGN.md) | [English translation](DESIGN.en.md)

> **Status: historical design record (Evolution), marked 2026-12-26.** This is the design of the
> first engine, first written in 2026-09 and last extended in 2026-12. It is kept as written: it is
> the record of how the harness evolved and of the reasoning behind decisions that still hold. It
> does **not** describe the current system. The current architecture is
> [ARCHITECTURE.md](ARCHITECTURE.md); the design ideas to read first are walked through in the
> [DESIGN-PRINCIPLES.md](DESIGN-PRINCIPLES.md).
>
> | In the first engine | Today |
> |---|---|
> | Engine `bin/cfg.py` (`render`, `migrate`, `status`, `doctor`, `mem`) | `bin/harness/` (`build`, `doctor`, `deploy`, `status`, `diff`) |
> | Deployment by link / junction into the repo | Copy: live is a copy of `build/<agent>/` |
> | `build/` tracked in git, staleness by manifest hash | `build/` gitignored and machine-specific; freshness by the build fingerprint |
> | 16 commands when that engine was retired (2026-11-03), linked one by one | 14 commands, rendered and projected per agent |
> | 3 Tier-2 modules, each loaded through a skill | 6 Tier-2 modules: three through a skill, three through a pointer |
> | Agents: Claude, OpenCode, WorkBuddy (deferred) | Claude Code, OpenCode, Codex CLI, DeepSeek Harness |
>
> §7 is the phase plan of that engine. P1–P3 carry completion dates and P4–P5 carry none; the
> engine they were planned for has since been retired, so the table is no longer a roadmap.
> Everything below this note — the two notes that follow included — is kept as written.


> **Engine note (2026-11-03).** The content pipeline now lives in `bin/harness/` —
> `$CONFIG_REPO` is retired from content: live is a copy of `build/`, and asset pointers use
> `{{ref:<canonical-path>}}` (resolved per agent at build time, and it must resolve — an
> undeployed target fails the build). Device values (`$WORKSPACE`,
> `$WORK_AREA_DEFAULT`) are likewise written `{{env:...}}` and baked into `build/` — which makes
> `build/` machine-specific by design. Runtime paths under the agent's own tree are written
> `{{home}}` (projected to `~/.claude` or `~/.config/opencode`), so a shared command never
> hardcodes either root.
> `build` (canonical → build/), `diff` (build ↔ live), `deploy` (copy to live), `doctor`
> (content guardrails + build freshness). Four repo-harness skills drive it:
> `build-harness`, `review-harness`, `deploy-harness`, `sync-harness`.
> `bin/cfg.py` is retired and lives in the private archive, not in this publication; it is kept only for the
> settings-axis logic that was deliberately left out of the migration (D6). Every
> `cfg render|migrate|status` reference below is history, not the current CLI.
>
> **Public edition note (2026-12-25).** This repository is the public edition of a private
> development repo. `archive/` and `records/` (retired content; decision, review, deployment and
> migration records) are not published — references to them below resolve only in the private repo.
> The development repo carried a different name; it is written `agent-harness` throughout this
> edition. Its commit history is not part of this edition either, so commit hashes cited below
> resolve only there.

> 状态：方案 v3（v2 基础上纳入 2026-10-27 范围调整：workbuddy 延后、opencode 走 go 订阅、首版 opencode-only）；实施从 P1 开始。
> 决策记录：
> - 新仓库 `weeform/agent-harness`，完整导入 claude-config 历史（39 commits，起点 `8dd9036`）。
> - 兼容目标 = claude + opencode；workbuddy 移出（2026-10-27：机制不透明，待需要时边测边迭代；调查成果保留于 §3）。
> - 2026-10-27 仓库重置为设计基线：清掉旧快照（git 历史保留），按 vibe-scaffold agent-init 约定重建 repo harness（双概念边界见根 AGENTS.md）；claude 侧迁移完成前，claude-config 仍是 live source of truth。
> - 企业 IM 的 MCP 不入库（用户决策，2026-09）。
> - 统一 memory 采用「文件为本」路线（A），MCP 路线（B）留作后期可选扩展，见 §5。

## 0. 目标（用户 6 条需求）

1. 指定 agent → 只迁移该 agent 的配置（repo → 本地）。
2. 不指定 agent → 默认全部迁移。
3. 与 agent 无关的内容（skills、commands、memory、CLAUDE.md @引用的工作原则、4 个 agents）由所有 agent **共享同一份真实内容**（symlink/文件引用，优先直接引用配置仓库，不多份保存）。
4. 仓库内有 **memory 管理工具**：随时查看/修改/删除条目。
5. 未来接入新 agent 时**可扩展**。
6. 全新设备上只有这个 repo 时，能**快速正确完成部署**。

> **范围边界（2026-09-24 决策）**：只管 profile 层级配置。判断按**物理位置**：`~/.claude`、`~/.workbuddy`、`~/.config/opencode`、本 repo canonical/ = 范围内；任何项目目录内的内容 = 范围外（本期不考虑）。项目 memory 因物理上住在 `~/.claude/projects/` 下而纳入。workspace = 平级数据仓（独立 repo 自备份），不纳入，仅作软依赖（§9-1、§11）。

## 1. 总体架构：三层分离

```text
┌─────────────────────────────────────────────────────┐
│ canonical/   ★ 唯一真实内容（agent 无关）            │
│   principles+memory / skills / commands / agents正文 │
│   + 第三方档案归档（external，deferred）              │
├─────────────────────────────────────────────────────┤
│ adapters/    每 agent 一个（新 agent 唯一要写的东西）  │
│   claude/  opencode/  workbuddy/  _template/         │
│   adapter.yaml + 模板 + frontmatter overlay           │
├─────────────────────────────────────────────────────┤
│ deploy       bin/cfg.py CLI：migrate/mem/status/...   │
│   canonical 经 adapter 渲染/链接 → 本地 agent 目录     │
└─────────────────────────────────────────────────────┘
```

> workbuddy adapter：设计保留（§2、§6.2），实施无限期延后（2026-10-27，见 §3 状态注记）。

## 2. 目录结构

```text
agent-harness/
├── bin/cfg.py                  # 单文件 Python CLI（stdlib + PyYAML；D1 2026-10-27）
├── manifest.yaml               # 仓库元数据：内容清单、agent 清单、schema 版本
├── DESIGN.md                   # 本方案
├── canonical/                  # ★ 真实内容，只存这一份
│   ├── principles/
│   │   ├── entry.md            # 原 CLAUDE.md 规则部分（优先级链/yield规则/分类门）
│   │   └── memory/             # 17 个手写记忆模块（真身）
│   ├── external/
│   │   └── workbuddy/          # WorkBuddy memory 目录 link 直连目标（Win=junction / mac=symlink）
│   │       └── <uuid>_memory.md#   （WorkBuddy 维护；*.bak gitignore）
│   ├── skills/                 # 5 skills（仅保留协议/知识型：investigation-protocol / log / subagent-delegation / todo / workflow-discipline）
│   ├── commands/               # 23 commands（含 overnight/probe-models/workspace*/company-git 迁移项；agent-tech/ai-news 移至 workspace repo `.claude/commands/`，2026-10-27）
│   ├── agents/                 # 4 角色 agent：正文 + 共享 frontmatter(name/description)
│   ├── patterns/ schemas/ templates/ reference/ scripts/   # 含 auto-session-log.sh
│   └── mcp/                    # MCP 模板（暂无源，待 P3 评估；企业 IM 的 MCP 不入库）
├── adapters/
│   ├── _template/              # cfg add-agent 脚手架
│   ├── claude/
│   │   ├── adapter.yaml        # P3 部署契约：memory 整目录 link + skills 显式 entries + commands/user/ + settings variants + thin-claude-md entry
│   │   ├── settings.{glm,kimi}.json  # 网关变体模板（${vars}/${secrets} 部署时渲染；hook 内联；共享段跨变体一致——tests 守卫）
│   │   └── overlays/agents/    # claude 专属 frontmatter(tools/model: opus)
│   ├── opencode/
│   │   ├── adapter.yaml
│   │   ├── opencode.json.template   # $schema + websearch（纯 JSON，无注释：产物落 opencode.json；skills 走 build 拷贝，不在这里直引）
│   │   ├── cli.json.template
│   │   └── overlays/agents/         # mode/model 专属字段
│   └── workbuddy/
│       ├── adapter.yaml
│       ├── settings.template.json
│       └── overlays/agents/         # permissionMode/skills/model 专属字段
├── build/                      # 渲染产物（提交入库 + staleness 检测）
│   ├── AGENTS.md               # principles+Tier1 memory 展平全量（OpenCode 全局文件直连）
│   ├── AGENTS.slim.md          # ≤8KB 核心规则（WorkBuddy guidance 上限）
│   └── {claude,opencode,workbuddy}/agents/*.md   # 正文+overlay 合并结果
│       {claude,opencode,workbuddy}/commands/*.md # 前言键按 adapter 裁剪 + 命令引用方言投影
├── archive/                    # 原 _retired（含 skills/scripts retired）+ memory 删除归档；迁移日志/REVIEW 在 records/
│   └── memory/
├── state/                      # ★ 本机状态，gitignored
│   ├── deploy-manifest.json    # 部署目标 hash/期望link → drift 检测
│   ├── secrets.env             # 本机 token，永不入库
│   └── parked/                 # 迁移时被链接替换下来的本地原内容（安全协议，见 §6.4）
├── records/  README.md         # records=迁移日志/REVIEW 历史（整目录自 claude-config 迁入）；README=P5 重写
└── .gitignore                  # state/、*.bak、settings.local.json、backup*/ 等
```

**构建产物规则**：`build/` 内容必须**路径无关**（不含任何绝对路径），保证双平台/多设备可移植；凡含 repo 绝对路径的产物（thin CLAUDE.md）一律为**部署时在目标侧渲染**，不提交。

## 3. 三 agent 兼容性调查结论（2026-09 实测）

> **状态（2026-10-27）**：workbuddy 已移出兼容目标（机制不透明，待需要时边测边迭代）。本章调查成果完整保留，供将来 workbuddy 迭代直接复用；§8 #1/#2/#3/#6/#8、§9-2 的待实测项与 §5-③ 的直连归档一并挂起。

### 3.1 WorkBuddy 决定性证据（app.asar 反编译）

```js
// workbuddy-server/src/prompts/user/sections/project-context-section.ts
var GUIDANCE_FILES = ["CODEBUDDY.md", ".codebuddy/CODEBUDDY.md", "AGENTS.md"];
var MAX_GUIDANCE_CHARS = 8e3;   // 指令文件注入上限 8000 字符
```

WorkBuddy = Claude Code 近亲（内嵌 CodeBuddy Code 引擎）；skills 格式与 Claude 完全一致（连迁移标记文件都相同）。

### 3.2 配置兼容矩阵

| 配置类型 | Claude | OpenCode | WorkBuddy | 共享结论 |
|---|---|---|---|---|
| Skills（5） | `~/.claude/skills` | config `skills` 直引 repo 路径 | `~/.workbuddy/skills`，同款 SKILL.md | ✅ 单文件零改造共享 |
| Commands（23） | `~/.claude/commands` | file-based commands 目录（#7 已实测，取 `commands/`） | `~/.codebuddy/commands`（**用户级待实测 #1**） | ✅ 单文件共享（frontmatter 键加法关系） |
| Agents（4） | `tools:/model:` | `mode:/model:` | `name/description/tools/model` 同构 + `permissionMode/skills` 加法字段 | ✅ 正文共享 + 每 agent overlay 渲染 |
| 工作原则+memory | CLAUDE.md `@import`（**跨目录待实测 #4**） | 只认 AGENTS.md：全局 `~/.config/opencode/AGENTS.md` ✅（`instructions` 配置 = 无效，禁用） | 项目级 CODEBUDDY.md/AGENTS.md（8KB 上限）；用户级入口**待实测 #2** | ⚠️ 渲染器多入口（§4） |
| settings/网关 | settings.json | opencode.json（+ 运行时 opencode.jsonc，由 /user:probe-models 维护） | 自己的 settings.json | 各自模板，token 不入库 |
| MCP | mcp 配置 | `opencode.jsonc mcp` | mcp-approvals/插件 | 企业 IM 的 MCP 不入库（决策） |
| Hooks | settings hooks | 需 plugin | 插件 hooks | 各自 adapter 可选项 |
| 插件生态 | 市场+markdown | JS 插件 | 自家 marketplace | ❌ 互不兼容；共同扩展点只有 **MCP** |

### 3.3 自动 memory 机制矩阵

| | Claude | OpenCode | WorkBuddy |
|---|---|---|---|
| 有无 | ✅ 内置 | ❌ 无原生（issue #16077 open；插件可选） | ✅ 内置 |
| 形态 | 多文件+`MEMORY.md` 索引（每条带 `originSessionId`） | 只有会话转录（`opencode.db` SQLite） | 单体 `User Memory Profile`（35KB、Version 递增、整体重写 + `.bak`）+ 用户级 `MEMORY.md` |
| 本机现状 | 7 项目 10 条（09-23 还在更新） | 无 | `<uuid>_memory.md` V38 + MEMORY.md 2KB |
| 备份策略 | **直连写入，零同步** | 无可备 | **目录级 link 直连，零同步**；兜底 harvest 单向导出 |

### 3.4 由调查产生的设计约束

1. **8KB 上限** → `AGENTS.slim.md`（进 slim 的条目按 entry.md 定义的优先级顺序截取，规则确定性生成，防 full/slim 漂移）。
2. **按条目链接，不整目录替换**（skills/commands/agents 目录混有各 agent 自装内容，如 WorkBuddy 6 个市场技能）；例外：`~/.claude/memory` 与 `~/.workbuddy/memory` 是**整目录真身独占**（claude 手写真身 / workbuddy 独占写入），可**整目录 link**——`mode: link` 由引擎按平台解析（Windows=junction，macOS=symlink），adapter 里绝不写死 junction。前提：该目录内不得有条件块（见 §10.3，条件块需渲染，整目录 link 会原样泄漏另一分支）。
3. **`~/.workbuddy/MEMORY.md` 等身份文件不部署占位**，只 harvest 快照（WorkBuddy 是写入方）。
4. **agent 自产内容不回流 repo**：按条目链接下，agent 新建的 skill/commands 落在本地真实目录（不在 manifest 内），与 repo 天然隔离。

## 4. 共享策略（要求 3）

| 内容 | 真实位置 | Claude | OpenCode | WorkBuddy |
|---|---|---|---|---|
| 手写 memory 14 文件 | `canonical/principles/memory/` | 整目录 link `~/.claude/memory` + thin CLAUDE.md（部署时渲染，@import 指 repo） | 展平进 `build/AGENTS.md` | 展平进 `AGENTS.slim.md`（项目级） |
| principles entry | `canonical/principles/entry.md` | 同上 | 同上 | 同上（≤8KB） |
| WorkBuddy 档案 | `canonical/external/workbuddy/` | 不消费 | 不消费 | `~/.workbuddy/memory` 整目录 link 直连 |
| skills 5 | `canonical/skills/` | 逐条 link `~/.claude/skills/<name>` | config `skills` 直引 repo 路径 | 逐条 link `~/.workbuddy/skills/<name>` |
| commands 23 | `canonical/commands/` | 逐条 link `~/.claude/commands/<name>` | 渲染产物逐条 link `build/opencode/commands/`（#7） | 逐条 link `~/.codebuddy/commands/<name>`（#1） |
| agents 4 | `canonical/agents/` | link → `build/claude/agents` | link → `build/opencode/agents` | link → `build/workbuddy/agents` |
| patterns/templates/scripts | `canonical/` | `$CONFIG_REPO` 环境变量引用 | `$CONFIG_REPO` 路径引用（命令直读支持资产） | 项目级引用 |

**OpenCode 入口（已验证）**：全局 `~/.config/opencode/AGENTS.md` 会被首先加载，然后是工作区向上的 AGENTS.md 链 → 部署 = `link ~/.config/opencode/AGENTS.md → build/AGENTS.md`。⚠️ 禁用 `instructions` 配置字段（V2 接受但不生效）。

**链接平台解析（mode: link，不写死 junction）**：

```text
mode: link  →  运行时解析：
   win32:     junction（无需特权） > symlink（开发者模式） > copy+hash 兜底
   darwin/lnx: symlink（无需特权，ln -s / os.symlink 直接可用）
```

- 所有部署链接建在 repo 外（本地 agent 目录 → repo 内），cfg 管理范围内 repo 无 symlink → 普通 `git clone` 零要求（`core.symlinks` 无关）。例外：repo harness 自带的 `.claude/skills` symlink（完整性检测见 P4 doctor）。
- `cfg doctor` 打印本机所选策略；`state/deploy-manifest.json` 记录**期望 link** 与实际实现，`cfg status` 检测 drift（copy 类比 hash，link 类比 target 存在性）。

## 5. Memory 统一管理（路线 A；B 留作扩展）

### 5.1 三类记忆、统一入口

| | 来源 | 机制 | 日常维护 |
|---|---|---|---|
| ① 手写 memory | 你 | 真身在 `canonical/principles/memory/`，三家经指令管道读（§4） | 正常编辑（`cfg mem`） |
| ③ WorkBuddy 档案 | WorkBuddy 会话 | `~/.workbuddy/memory` 整目录 link 直连（Win=junction，mac=symlink） | 仅 git 提交（放宽节奏，`*.bak` 忽略） |
| 提炼固化 | 你（人工决策） | `cfg mem import-auto` 把②③值得固化的条目提炼进① | 人工判断（唯一恒定手动环节） |

三家的**读**由指令管道解决（无插件无服务）；**写**各有出口。OpenCode 无原生写入端，需要时再上路线 B。

### 5.2 cfg mem 命令（要求 4）

```text
cfg mem list [--all]               # 统一查看 ①+②+③（--all 含自动memory），id = file#slug
cfg mem show <id>
cfg mem edit <file>                # $EDITOR 打开
cfg mem add --to <file> "正文"      # 追加条目
cfg mem add --file <name>          # 新建模块 + 自动登记 entry @import
cfg mem rm <id>                    # 移入 archive/memory/（墓碑）
cfg mem mv <id> --to <file>
cfg mem import-auto <id>           # ②③ → ① 提炼（人工决策）
cfg mem harvest                    # 快照③（及②兜底）+ git 提交提示；挂进 cfg status/bootstrap 顺带执行
```

任何①变更后自动：重渲染 `build/AGENTS.md`（`AGENTS.slim.md` 随 workbuddy 延后，见 §7）+ 同步 entry @import 列表 + 提示（或 `--commit`）提交。git 历史即版本管理。

### 5.3 路线 B（预留，非本期）

若将来需要"在 OpenCode/WorkBuddy 会话里一句话存进统一记忆"：加一个**文件后端**的 MCP server（可做成 `cfg mem serve-mcp`，存储仍是 repo 里的 md），三家 MCP 配置各加一条指向它——存储与版本管理不变，架构不用改。三家均支持 MCP，是唯一共同扩展点（插件生态互不兼容）。

## 6. CLI 设计

### 6.1 迁移（要求 1+2）

```text
cfg migrate [agent...]        # 无参=全部；指定=子集。幂等，可重复跑
cfg status                    # 每 agent：✓同步 / ⚠drift / ✗未部署 / 缺token；顺带 mem harvest 提醒
cfg doctor                    # python/链接能力/路径/agent 探测
cfg bootstrap                 # 全新设备一键（见 6.3）
cfg add-agent <id>            # _template 脚手架（要求 5）
```

单 agent 流程：`detect → render → link → settings（缺 token 交互→state/secrets.env）→ verify`。

> 默认集（无参/全部）= manifest 中已启用的 adapter；被延后的 adapter（workbuddy）保留在仓库但默认排除，仅显式指定时部署（2026-10-27，§3 注记）。

### 6.2 adapter.yaml 契约

```yaml
id: gemini
name: Gemini CLI
detect:  { cmd: "gemini --version" }
install: "npm install -g @google/gemini-cli"
targets:
  - { src: canonical/skills/log, dest: "~/.gemini/skills/log", mode: link }   # link=平台解析
  - { src: build/AGENTS.md, dest: "~/.gemini/AGENTS.md", mode: link }
entry:  { renderer: flat-agents-md }        # 共享渲染器：flat-agents-md / thin-claude-md / agent-frontmatter
settings: { template: settings.template.json, dest: "~/.gemini/settings.json", secrets: [GEMINI_API_KEY] }
        # 单映射 = 一个部署期渲染文件；也可以是列表（一个 agent 部署多个，如 opencode 的
        # opencode.json + agent-env.json）。渲染产物落 state/rendered/<agent>/，绝不进 build/。
verify: "gemini --version"
```

### 6.3 bootstrap（要求 6）

```text
git clone git@github.com:weeform/agent-harness.git ~/github/weeform/agent-harness
cd ~/github/weeform/agent-harness && python bin/cfg.py bootstrap
```

`doctor` → `detect`（已装 agent 扫描，`--install` 可选）→ `migrate --all` → secrets 交互（写 `state/secrets.env` + 渲染各 agent 本地 live 配置，gitignored）→ `verify` 逐 adapter 冒烟 → 状态总表。全程幂等；`state/` 本机私有，多设备不冲突；内容变更走 git。

### 6.4 迁移安全协议（从"备份 repo"转为"repo 即 live"的关键）

部署是**破坏性步骤**（把本地真实目录换成链接），必须分级处理已存在目标：

```text
目标已存在：
  ① 内容与 canonical hash 一致   → 安全：原内容移入 state/parked/，原位替换为 link
  ② 内容不一致（有本地改动）      → 拒绝静默覆盖：提示 diff，--merge（逐条对比）或人工处理
  ③ 目标不在 manifest（agent 自产）→ 不动，留在本地（见 §3.4-4）
任何删除动作前，原内容都先进 state/parked/（永不物理删除）
```

推论：链接建立后，agent 经链接写入 canonical 的改动会直接呈现为 **git dirty tree**——`cfg status` 必须显式报告"谁改了什么"，提示及时提交（这是 feature：改动天然入库；风险靠 status 兜住）。

### 6.5 secrets 规则

- repo 内一律 token-stripped 模板（settings 网关变体一并纳入 `adapters/claude/`，附差异说明——修复历史遗留缺口）。
- 真 token 只在 `state/secrets.env`（gitignored）；live 配置（如 `~/.claude/settings.json`）由 cfg 渲染模板+secrets 生成在目标侧，不入库。
- 沿袭既有约定：机器适配写回 token 剥离，secrets 永不提交。

## 7. 实施阶段

> **2026-10-27 重排**：首版 opencode-only——先在 opencode（go 订阅）上验证 canonical/adapters/build/cfg 全链路；Claude 侧过渡期继续用现有 `~/.claude`（claude-config 冻结新功能、只维护），P3 再迁。workbuddy 无限期延后（§3 注记），slim 渲染器（其唯一消费者）随之延后。
>
> **状态维护规则**：阶段完成后在阶段名后追加「（已完成 YYYY-MM-DD）」，当前阶段 = 第一个没有该标注的行。这是阶段状态的唯一出处；不要在别处再写「当前进度」。

| 阶段 | 内容 | 验收 |
|---|---|---|
| **P1**（已完成 2026-10-27） | 目录骨架 + `git mv` 迁移（memory→canonical/principles、_retired→archive、settings.template→adapters/claude 含变体、scripts→canonical、auto-session-log.sh→canonical+hooks模板）+ `.gitignore` 更新 + **建 `vars.yaml`（§10）并修 `memory/identity.md` 过期路径（`$CLAUDE_CONFIG=~/github/weeform/claude-config` → `$CONFIG_REPO=~/github/agent-harness`）** | 文件就位，历史可溯；变量表就位 |
| **P2**（已完成 2026-10-27） | `cfg.py`（migrate/status/doctor/mem 核心 + **vars/secrets 渲染（§10.3）**）+ **opencode adapter（go 订阅：无 provider/token 渲染，`opencode.json.template` 的 providers 段降为可选；2026-10-30 去注释并更名）** + 安全协议 6.4 | opencode 侧部署 status 全绿；canonical 经 adapter 渲染/链接生效；commands 全局目录实测（#7） |
| **P3**（部署链路已完成 2026-11-02，`cfg mem` 写侧仍开放） | **claude adapter**（Claude 侧从 claude-config 迁入；skills target 须显式 entry 列表，禁止整目录 glob）；**memory 部署形态 = 整目录 link**（`~/.claude/memory` → `canonical/principles/memory/`，`mode: link`：Win=junction / mac=symlink）+ thin `~/.claude/CLAUDE.md`（11 条 `@import ./memory/*.md` 路径不变）；**前置**：把 `web-search.md` 的 Search Priority 条件块搬进 `entry.md`（memory 目录必须无条件块，否则整目录 link 会把另一分支原样读进 claude）；**cfg mem 写侧**（edit/add/rm/mv/import-auto/harvest，§5.2——P2 只交付 list/show 只读）；完成 pilot #4 | 部署结果与当前 `~/.claude` 等价（status 全绿）；settings 从 vars.yaml+secrets.env 渲染生成 |
| **P4** | bootstrap + add-agent + rollback（§9-16）+ 契约文档 + workspace 软依赖检查；**doctor 增检测：repo 内 `.claude/skills` symlink 完整性（Windows clone 无 symlink 支持时退化为普通文本文件，需重建）** | 模拟新设备演练通过 |
| **P5** | 旧 claude-config 归档、claude-migrate skill 指向新流程、README 重写（仓库定位已变） | 旧 repo 打 archived 标记（依赖 P3 完成） |

## 8. 待实测清单（pilot）

| # | 项目 | 影响 | 兜底 |
|---|---|---|---|
| 1 | WorkBuddy 桌面端用户级 `~/.codebuddy/commands`、`~/.codebuddy/agents` 是否生效 | commands/agents 对 WB 用户级不可用 | 项目级 `.codebuddy/` 部署 |
| 2 | WorkBuddy 用户级 guidance 入口（还是只有项目级） | 用户级原则到不了 WB | 依赖项目入口（§9-1） |
| 3 | 8KB 上限：单文件还是总量 | slim 切分策略 | slim 渲染器 |
| 4 | Claude thin CLAUDE.md `@import` 跨目录指向 repo | 用户级原则到不了 Claude | copy+hash 跟踪（文件极小） |
| 6 | WorkBuddy 对 memory 目录整目录 link（Windows=junction / mac=symlink）的接受度（会不会校验/还原目录） | ③改走 harvest | copy + `cfg mem harvest` |
| 7 | ✅ OpenCode file-based commands 全局目录确切名称/位置（2026-10-27 实测关闭：全局 `command/` 与 `commands/` 均生效，部署目标取 `commands/`；`opencode run` 不展开 slash，TUI 生效。详见 `docs/opencode-spike-2026-10-27.md`） | commands 部署目标 | 逐条 link 到正确目录 |
| 8 | WorkBuddy `CODEBUDDY.md` 是否支持 `@import`（官方示例暗示支持） | slim 是否可改为 thin+@import（免 8KB 截断） | 用截断版 slim |

## 9. 已识别缺口 / 遗漏（评审结论）

### 必须补（已排期）

1. **项目级配置本期排除**（2026-09-24 已决策）：只专注 profile 层级；项目目录内一律不考虑（含 workspace 的 AGENTS.md/.claude、各项目配置）。项目级故事（`cfg link-project`、workspace 作首个试点）留待未来再设计。workspace 归为平级数据仓：不纳入、不复制，仅 manifest 软依赖声明 + bootstrap 检查提醒。
2. **WorkBuddy 身份文件备份范围**：`SOUL.md/IDENTITY.md/USER.md/MEMORY.md` 是 WB 特有 persona/记忆，方案原完全没提 → 至少纳入 harvest 快照（`canonical/external/workbuddy/`），是否也 link 待 #2 结果。
3. **hooks/scripts 归属显式化**：`auto-session-log.sh` + SessionEnd hook 模板进 canonical/scripts + claude adapter（P1 排入）。
4. **settings 变体 token-stripped 备份**（历史遗留 pending fix）随 P1 一并解决。

### 需要注意的不合理/风险点（已给处置）

5. **repo 角色反转的风险**：从"备份只读"变为"live 即 repo"后，任何经链接的写入都直接污染工作树 → §6.4 安全协议 + status 显式报告；但这要求 `cfg status` 成为高频习惯，否则脏树累积。可选缓解：`cfg status` 输出浓缩为一行摘要。
6. **full/slim 双产物漂移**：WorkBuddy 8KB 截断意味着 WB 拿到的记忆少于 Claude——不平等是事实约束，但必须用**确定性优先级规则**（entry.md 定义）生成 slim，否则两份慢慢各改各的。已写入 §3.4-1。
7. **build/ 入库 vs 生成的两难**：入库=bootstrap 快、diff 可读，但有过期风险 → 用 manifest 记录输入 hash、`cfg status` 检测 staleness；不入库=首跑依赖渲染。已选入库+staleness。
8. **整目录 vs 逐条链接的规则不统一**（memory 整目录、skills 逐条）→ 已显式化为"独占目录整链、混合目录逐条"（§3.4-2），不是随手拍。
9. **`mode` 字段曾写死 junction（Windows 视角）**→ 改 `mode: link` 平台解析，mac 机器零配置（§4）。
10. **OpenCode `instructions` 配置是陷阱**（接受但不生效）→ 已在 adapter 模板标注禁用，入口改用全局 AGENTS.md（已验证支持）。

### 尚未想到层面的遗漏（本轮新识别，待决策/排期）

11. **运行时数据未明确划界**：`history.jsonl`、`projects/*.jsonl` 转录、`opencode.db`、file-history、tasks、shell-snapshots——方案没说"备份"还是"明确排除"。建议：**明确排除**（体量大、含敏感对话、非配置），写进 README 范围声明；想要的归档另走 log/外部工具。
12. **多账号/UUID 漂移**：WorkBuddy `<uuid>_memory.md` 换账号会换文件名；Claude `projects/<slug>` 换机器 slug 规则依赖 `CLAUDE_CODE_PROJECT_DIR_NAME`——repo 内会积累多来源文件，`cfg mem list --all` 需按来源标注，避免误当重复。
13. **Windows 大小写不敏感 + git `core.ignorecase`**：skill/命令目录名跨平台（Win↔Mac）改名可能产生诡异 diff；约定 canonical 内目录名全小写连字符。
14. **并发写窗口**：Claude 直写②、WorkBuddy 直写③的同时如果跑 `git add`，可能抓到半写状态。缓解：harvest 提交前读两次大小/校验，或仅在 agent 空闲时快照（实现细节，P3）。
15. **契约自身的演进**：`adapter.yaml` schema 版本变化时如何兼容旧 adapter → `manifest.yaml` 已有 schema 版本字段，P4 文档里写迁移规则。
16. **回滚能力缺失**：`cfg migrate` 有安全协议但没有 `cfg rollback <agent>`（把 link 还原成 state/parked 里的原内容）。新设备无所谓，本机误部署需要退路 → 建议 P4 加入（数据都在 parked，实现成本低）。
17. **dry-run 的 settings plan 保真度**：`migrate --dry-run` 的 settings 计划读磁盘上现存 `state/rendered/<agent>/*`（本轮 render 未落盘）→ plan 可能过期（2026-10-27 cfg.py 审码 L1）。
18. **park 边界**：同秒同 dest 二次 park 触发 FileExistsError；跨卷 park 走 copy+delete（原内容已先完整落 parked）。本机布局下理论边界（2026-10-27 审码 L5）。
19. **always-on 体量（review I6，未排期）**：`build/AGENTS.md` 现 44,334 B（按 bytes/4 估算 ≈11.1k tokens，2026-11-01 实测字节数），每个 opencode 会话都要付。**"~50KB" 是用户拍定的大致上限，未实测、无平台依据**——`docs/dependency-map.md` 与 review checklist 把它当参考线，属约定而非测量。待办：① 按模块测真实 token（字节≠token，中英混排差异大）；② 定一个可辩护的上限（或确认 50KB 够用）；③ 把"天然可按需加载"的内容下沉到 Tier-2/skill，候选：`quality-assurance`（5.6K，评审模板/流程细节）、`identity` 的设备表（`session-protocol` 已完成：7.2K → 3.7K，2026-11-01）；④ 下沉时同步 `entry.md` 注册表、`subagents` 的 skill 映射与 review checklist。触发：下次 review 或超 55KB。验收：上限有书面依据，且下沉后规则不重复（Tier-1 只留触发点 + 指针）。

## 10. 变量管理（两文件 + 一条消费规则）

> 原则：**共享的永远 token-stripped，真密钥永远 gitignored**；变量按"消费方式"分类管理，而不是塞进一个大文件。
> 关键约束：链接部署的文件（skills/memory）由 agent 运行时直读，cfg **无法也不可**对其做变量替换（渲染=拷贝=破坏单一真身）；只有模板类文件走部署时渲染。**例外：commands** —— 命令天然是 per-agent 产物（frontmatter 键集与调用语法都随 agent 变），P2 之后改为「渲染产物 + link 到 build」（见下方「命令引用」）。

### 10.1 变量清单（2026-09 全仓收集）

**A. 密钥（绝不进共享文件；引用名见 vars.yaml `gateways.*.token`）**：glm/bigmodel（settings.glm.json，coding plan vs API key 待确认）、kimi（settings.kimi.json，2026-10 新增变体）、live settings 本体。

**B. 网关/模型（2026-09 快照：三 agent 重复维护，最值得集中；现行变体以 vars.yaml `gateways` 为准——glm/kimi，glm 的 coding plan vs API key 待确认）**：

| 变量组 | 值 | 现状问题 |
|---|---|---|
| bigmodel 网关 | `https://open.bigmodel.cn/api/anthropic` + `glm-5.3-flash[1m]`/`glm-5.3` | 只在 live settings，模板缺失 |
| GLM_coding_plan | 第三变体 | 只在本地 |
| active 变体 | 机器/预算决策 | 无处声明 |

> **opencode-go（2026-10-27）**：opencode 侧模型走官方 go 订阅（登录态，非文件变量），不消费网关 profile——上表网关变体仅由 claude adapter 渲染；`adapters/opencode/opencode.json.template` 的 providers 段降为可选（自备网关时才启用；2026-10-30 去注释并更名，产物为纯 JSON）。
> **agent 模型（2026-10-31，S8）**：4 个 opencode agent 的 `model` 唯一出处是 `vars.yaml models.opencode.<agent>`，overlay 只写 `${vars.models.opencode.<agent>}`，渲染期解析（未知引用即报错）。可用性靠 `/user:probe-models` 实测（订阅/地区相关），换模型只改 vars.yaml。另一 provider `opencode`（按量余额）与 go 订阅是两套计费，余额不足时探针判为 skip 而非禁用。

**C. 路径/位置**：`$CONFIG_REPO` = 运行中 checkout（`cfg render` 派生，clone 路径不限；identity.md 已同步）、`$WORKSPACE=~/github/weeform/workspace`（多个 workspace 语义能力软依赖）、会话日志落点 `workspace/logs/sessions/`、`~/.claude/{cache,logs}`（需预建声明）、clone 搜索位置 `C:/Repos|C:/src|`/`C:/git`（硬编码于 review-pr，清理项）、遗留 Mac 路径（`TMPDIR=/tmp/<user>_claude` 等，清理项）。

**D. 身份**：git 双轨（个人 vs 公司，company-git 按 repo 切）、WorkBuddy uuid（仅识别，不管理）。

**不算变量**（不提取）：permissions 白名单、hooks 接线、theme、frontmatter —— 配置本体，非环境值。

### 10.2 文件布局

```text
agent-harness/
├── vars.yaml                # ① [提交] 非密钥变量总表（唯一共享出处）
│   ├── gateways:            #   网关 profile：base_url + 模型映射 + token 引用名（不携带值）
│   │   ├── glm:      { base_url, models:{…}, token: GLM_TOKEN }
│   │   └── kimi:    { base_url, models:{…}, token: KIMI_TOKEN }
│   ├── defaults: { active_gateway: glm }       # 可被 local 覆盖
│   ├── models: { opencode: { architect, engineer, pm, researcher } }   # opencode agent 模型（订阅模型，非网关 profile）
│   ├── paths: { config_repo(引擎派生，见 §10.3), workspace, session_logs, cache_dirs, clone_search_dirs, work_area_default(仅设备 local) }
│   └── identity: { personal:{…}, company:{…} }
│
└── state/                   # ②③ [gitignored] 本机私有
    ├── secrets.env          #   KEY=VALUE：网关 token（唯一放密钥的地方）
    ├── vars.local.yaml      #   本机覆盖：active_gateway、路径差异（Mac）；现留空位
    ├── rendered/<agent>/    #   部署期渲染产物（settings: 条目）：设备值在此，绝不进 build/
    └── deploy-manifest.json #   渲染输入哈希 + 每目标部署记录（§6.4 安全协议的依据）
```

### 10.3 消费规则（三条）

| 消费方式 | 适用 | 怎么用变量 |
|---|---|---|
| **部署时渲染** | 模板类：`settings*.template.json`、`opencode.json.template`、hooks | cfg 用 `${vars.…}` + `${secrets.…}` 替换 → 目标侧 live 文件（不入库）。密钥只从 secrets.env 取，网关/模型只从 vars.yaml 取 |
| **约定固定值** | 链接类：skills/memory（运行时直读，不可渲染）；commands 例外，走渲染产物（见「命令引用」） | 只写约定路径（`~` 布局，各机器一致）；vars.yaml 对它们是权威文档，agent 可直接读。真出现设备分歧时才引入 OS 环境变量（触发条件明确，不预建） |
| **不复制，指出处** | workspace 内项目引用地址（`~/github/<org>/<project>` 等） | 单一出处留 workspace 项目卡片（数据仓自管）；agent-harness 只记 `paths.workspace` + manifest 软依赖清单。复制 = 双真身 |

`paths.config_repo` 是**引擎派生值**：`cfg render` 用运行中 `bin/cfg.py` 所在 checkout 填充 `${vars.paths.config_repo}`（环境变量 `CONFIG_REPO` 仅在指向真实 checkout 时生效），所以任何 clone 路径天然正确，不需要设备覆盖。

**Agent 条件块（P2 新增，机制非变量）**：canonical 源中单 agent 专属段落用 `<!-- agent:NAME --> … <!-- /agent -->` 包裹；cfg render 按产物目标 agent 保留/剔除（build/AGENTS.md 按 opencode，agents overlay 渲染按对应 adapter），未配对/嵌套/近似（near-miss）标记渲染期报错。约束：**条件块仅限 render 消费的文件**；link 运行时直读的文件（skills，以及 P-B 之前的 commands）禁用——含条件块的 memory 模块在 P3 claude 侧不得 raw link，须消费渲染变体。标记整行精确匹配且不识别 code fence——被 render 消费的文件不得在代码块内原样展示标记语法。首个用例：Web Search 工具链（当时在 `memory/web-search.md`，现在在 `principles/entry.md` 与 `agents/researcher.md`；claude=`WebSearch` + `WebFetch`（设 `skipWebFetchPreflight`）/`web-reader` MCP 兜底；opencode=webfetch 可用/websearch 视档位）。

**命令引用（2026-10-30 决策：规范方言 + 三区规则）**

- **规范方言**：canonical 中的 `/user:<id>` 是**规范命令引用**，不是 Claude 的表面语法。`<id>` 必须等于 `canonical/commands/<id>.md` 的文件名主干（现 16 个，实测引用与文件一一对应）；渲染期校验，未注册 id 或目标 adapter 未声明语法都是**硬错误**（fail closed，不静默保留错误引导）。
- **投影**：adapter 用 `commands.syntax` 声明表面形式（`claude=/user:{id}`、`opencode=/{id}`），渲染器只在**渲染面**投影。因此渲染面源文本零改动；命令语法只有一个事实来源（adapter），引擎不内置 agent 知识。
- **三区规则**（由消费方式决定，不是由文件类型决定）：

  | 区 | 文件 | 命令语法策略 |
  |---|---|---|
  | **Z1 渲染面** | `memory/*`（→ `build/AGENTS.md`）、`commands/*`（→ `build/<agent>/commands/`）、`agents/*` | 允许规范引用，渲染器投影；代码块内同样改写；需保留字面语法时用 `<!-- agent:NAME -->` 条件块，不引入转义语法 |
  | **Z2 直读面** | `skills/*`（settings 直引或 link） | **禁止**任何命令语法（含本方言）——用无语法措辞（"the standup command"） |
  | **Z3 原样面** | `templates/` `reference/` `patterns/` `schemas/` `scripts/`（被命令原样读取或复制进产物） | 同上禁止；写了就会泄漏成错误引导 |

- **可调用性是独立轴（P-D 落地）**：投影只解决"怎么调"，不解决"模型能不能调"。规范键 `model-invocable: false`（Claude 时代的 `disable-model-invocation: true` 仍作别名接受）；当前 12 个命令 user-only，`check-context`/`consult` 默认可被模型调用。按 agent 投影：claude → `disable-model-invocation: true`（P3 在 adapter 映射）；opencode → 丢弃（命令只在 TUI 展开，模型本无调用入口，意图天然满足）。
  模型面向文本（`build/AGENTS.md` 的入口 + Tier-1 memory）若"祈使 + 指向 user-only 命令"且整句不提用户 → 渲染期**硬错误**（带 `file:line`），必须改成 "ask the user to run …"。作用域刻意只限 AGENTS.md 输入：命令正文混有面向用户的输出与用法文本（如 `Run: /user:commit`），同一规则套上去会大量误报。
- **settings 产物格式（S4）**：`adapters/opencode/opencode.json.template` 是**纯 JSON（无注释）**，产物落 `~/.config/opencode/opencode.json`。需要注释的运行时文件（`opencode.jsonc`，由 `/user:probe-models` 维护）是另一个文件，部署不覆盖。
- **环境变量注入（2026-10-31，2026-11-01 / 11-02 修正）**：一套语义名字，两套注入机制，同一数据源（`vars.yaml` + `state/vars.local.yaml`）。claude 走 `~/.claude/settings.json` 的 `env` 块；opencode **无配置级 env**，走 `shell.env` 插件。插件本身（`adapters/opencode/plugins/env.js.template` → `build/opencode/plugins/env.js` → copy 部署到 `~/.config/opencode/plugins/`）**不含任何设备值**，运行时读 `~/.config/opencode/agent-env.json`；该 JSON 由 `settings:` 条目在部署期渲染进 `state/rendered/`（gitignored）再 copy 到 dest。**教训**：早先的版本把 `${vars.paths.workspace}` 直接渲染进 build 产物，造成两个后果——(a) `vars.yaml` 的 `~/...` 默认值不经展开就落到产物里（只有 `render_settings_text` 末尾做 `QUOTED_HOME` 展开，`substitute_vars` 不做），shell 引号内不展开 `~`，注入的路径即死值；(b) 产物按机器不同而不同，每次 render 都弄脏工作区。规则：**提交的 `build/` 产物必须设备中立**，设备值只出现在 `state/rendered/`。该规则落在 build 渲染入口（`substitute_build`），**不放在通用替换原语 `substitute_vars` 里**——原语同时服务 settings 渲染与 `cfg doctor` 的路径解析，`~/` 在两处都合法；早先把守卫做成原语上「默认严格」的开关，导致 doctor 在保留 `~/` 默认值的设备上直接崩（exit 2，2026-11-02）。`settings:` 支持单映射或列表（一个 agent 可部署多个部署期渲染文件）。注入 `CONFIG_REPO` / `WORKSPACE` / `WORK_AREA_DEFAULT`，只影响 shell 执行环境，模型仍按 identity 的规则 `echo` 取值，不做"猜路径"。
- **工作区路由（2026-10-31，2026-11-06 修正 remote 适用面）**：路由是**任务级**判断，不是设备级。`$WORK_AREA_DEFAULT`（设备默认）只作新建产物的兜底；实际区域由 workspace 侧的 `$WORKSPACE/scripts/area.py` + 注册表 `$WORKSPACE/areas.toml` 解析（优先级：显式 `--area` > 路径前缀 > git remote > 默认）。**git remote 只对 workspace 之外的路径生效**：仓内路径要么被路径前缀命中，要么就是"不属于任何区域"，此时本仓自己的 origin（`github.com/<me>/workspace`）只说明仓属于谁、不说明这次任务属于谁——此前让它参与匹配，导致 workspace 根、`work/_template`、`scripts/` 在设备声明 `work/acme` 的机器上一律判成 `personal`。该实现**归 workspace 仓**，路由契约由用户级 /log 技能承载；workspace 仓 AGENTS.md 记 resolver（identity 不再复制）。
- **设备值来源（2026-11-04）**：`{{env:...}}` 的解析顺序改为**进程环境优先**（`WORKSPACE` / `WORK_AREA_DEFAULT`，兼容旧 live claude settings 的 `WORK_AREA`；已提交的变体模板用的是 `WORK_AREA_DEFAULT`），其次 `vars.yaml` + `state/vars.local.yaml`；空值不覆盖。三道可见化：`build` 打印实际取值与来源（`env:WORK_AREA` / `vars.yaml(+local)`）；`fingerprint` 把**解析后的值**一起哈希，于是"在另一个设备值下 build 的树"会被 `deploy` 判为 stale 而拒绝；`doctor` 新增守卫——解析出的 `WORK_AREA_DEFAULT` 必须在 `<WORKSPACE>/areas.toml` 里（`tomllib` 解析，不自己实现 TOML 子集），未注册直接失败，注册表缺失时跳过并标 "unchecked"（workspace 是软依赖）。原因：此前本地文件是唯一来源，一台机器上被烘成了另一台的 `personal`（AGENTS.md + 4 个 memory/skill 文件共 8 处），渲染全绿、语义全错。
  - **被否的替代方案**（均有证据理由）：只改本地文件的值不动引擎——只修实例不修类别，同一次漂移已经发生过；build 期直接读 live `~/.claude/settings.json`——claude 专属，opencode-only 设备没有该文件（opencode 侧也无配置级 env）；让 `area.py` 改读设备文件——不解决"产物里已烘入的值"这一层，还多一个跨仓同步文件；让 `build` 硬失败而不是 `doctor`——`build_tree` 是纯引擎，测试用假 workspace，且新设备可能还没有 workspace 克隆，会把软依赖变成硬依赖。因此守卫落在 `doctor`：`build-harness` / `review-harness` 都先跑它。
  - **已知边界（明说，不假装覆盖）**：`personal` 本身是合法区域，所以"抄了另一台机器的合法值"这一层**doctor 守卫抓不到**——它只抓拼错/未注册（deploy 那步改用本机 `paths.work_area_default` 比对，补上了这一层，未在本机声明的设备仍只能靠人）；`areas.toml` 缺失时 `WORKSPACE` 也不做任何校验（同样跳过）；`build/` 因此对 shell 环境敏感，测试用 `tests/conftest.py` 统一清空这三个变量。
  - **收敛终点**：把 live settings 的 `env` 与 workspace 的 `area.py` 统一到 `WORK_AREA_DEFAULT`，然后删掉 `WORK_AREA` 别名——现在别名只服务 build 一侧，`area.py` 只认新名。
  - **环境写入（2026-11-06，deploy 步骤）**：设备默认 area 必须落在**用户环境**里。`area.py` 只读进程环境（`os.environ`，不读 User/Machine 注册表也不读任何文件），所以只写 `state/vars.local.yaml` 时 build 用它、运行期永远看不到——实测该名在 User/Machine 与 pwsh/git-bash 全为空，`resolve()` 里 `WORK_AREA_DEFAULT` 那条兜底分支因此从未被走到。因此 `deploy` 增加一步（`--no-env` 跳过）：候选来自 `<WORKSPACE>/areas.toml`（软依赖，缺失/读不出 → `unchecked` 不失败），建议值来自 `paths.work_area_default`。**已设置且与本机声明一致才不提问**（注册表是全设备同一份，成员资格 ≠ 本机意图——"抄了另一台机器的合法值"正是它抓不到的那类，所以比对的是本地声明）；未设置、未注册或与本地声明不一致时：TTY 下端内提问（Enter = 保持现值；当前值不是注册区域时 = 建议值，`0` = 跳过），非 TTY 且无 `--area` 时只打印差异与待办命令、不写入；未知 area 是硬错误（exit 2，防拼错静默落错目录）。写入失败（含权限被拒）与回读不符都 exit 2；成功文案必须说明**只对新会话生效**。位置刻意在**构建新鲜度门禁之前**：新设备可能还没有可用 build，而这不该挡住唯一能让路由生效的步骤。被否方案：让 `area.py` 改读 `state/vars.local.yaml`（引入跨仓文件依赖，且"产物已烘入旧值"那层仍未解）；让 `doctor` 代劳写入（pre-flight 只读是它现在的性质，守卫与修复不混）。
  - **实现约束**：这条守卫用 `tomllib` 读注册表，因此**引擎要求 Python ≥ 3.11**（此前只有 `canonical/scripts/pyproject.toml` 声明 ≥3.10）；注册表读不懂时按"无法校验"失败并给出具体原因，不伪装成"该区域未注册"。
- **memory 指针（2026-10-31）**：canonical 文本引用 memory 模块统一写 `$CONFIG_REPO/canonical/principles/memory/<name>.md`。两种部署态写法都禁止，且都会悬空：裸 `memory/<name>.md`（claude 侧真身是 `~/.claude/memory/`，opencode 侧展平后没有该目录）与 `~/.claude/memory/<name>.md`（写死 claude 路径，opencode 无此目录）。会随产物外流的文本（如 `templates/plan-template.md` 的注释）改用 prose，不写路径。`cfg doctor` 与测试双向守这条（命中即失败），扫描范围含 support 下的 `.sh/.py/.mjs/.toml/.txt`。
- **迁移状态**：P-A（`build/AGENTS.md` 投影）、P-B（命令产物化 + adapter 切到 `build/opencode/commands/`）、P-C（Z2/Z3 去语法，35 处清零 + `tests/` 硬门）均已完成 2026-10-30。S1 的语法轴至此收口；剩余 P-D（可调用性轴）与 P-E。claude adapter（P3）的命令 `dest` 必须是 `commands/user/`，与 `/user:{id}` 投影同源，否则语法不一致。

### 10.4 结论（回答"要不要一个大变量文件"）

- **API key**：提取，但进 gitignored `state/secrets.env`，不进共享文件；vars.yaml 只记引用名。
- **模型/网关**：提取进 `vars.yaml gateways` —— 非密钥、跨设备复用（2026-09 现状：三 agent 重复维护），集中后改一处生效（现仅 claude 消费，见 §10.1 注记；将来 workbuddy 恢复或 opencode 启用自备网关时受益面再扩大）。
- **路径**：workspace 等约定值进 `vars.yaml paths`；重点是**约定统一 + 过期值清理**（identity.md 教训），而非模板化。
- **不搞单一混合文件**：密钥与非密钥混放要么泄露、要么引入脱敏流程；拆两个文件后规则一句话即可执行。

## 11. 决策记录（沿袭 + 新增）

- 机器适配写回 token 剥离；secrets 永不提交。
- 迁移方法论来自 MIGRATION-LOG-2026-08-mac.md / MIGRATION-LOG-2026-09-windows.md（历史已随仓库导入）。
- 企业 IM 的 MCP 明确排除（用户决策 2026-09）。
- 统一 memory = 路线 A（文件为本）；B（MCP）留作扩展（用户问答 2026-09）。
- `~/.workbuddy/memory` 整目录 link 直连（Win=junction，mac=symlink）、`mode: link` 平台解析（用户问答 2026-09）。
- workspace 保持平级数据仓不纳入，仅作软依赖声明（manifest dependencies + bootstrap 检查提醒，不做链接/拷贝）（用户问答 2026-09）。
- 范围边界：只管 profile 层级（按物理位置划分：`~/.claude`、`~/.workbuddy`、`~/.config/opencode`、本 repo canonical/ = 内；任何项目目录内 = 外）；项目 memory 因住在 profile 目录下而纳入（用户决策 2026-09）。
- 变量管理 = `vars.yaml`（提交）+ `state/secrets.env`/`state/vars.local.yaml`（gitignored）+ 三条消费规则；密钥与非密钥分文件（§10，用户问答 2026-09）。
- **2026-10-27**：workbuddy 移出兼容目标（机制不透明，待需要时边测边迭代；§3 调查成果保留）；opencode 模型走官方 go 订阅（无 provider 变量，见 §10.1 注记）；首版 opencode-only（P2/P3 重排见 §7 注记），Claude 侧过渡期继续由 claude-config 部署（冻结新功能、只维护）；仓库重置为设计基线（vibe-scaffold agent-init 脚手架）。
- **2026-10-30**：命令引用走**渲染期投影**（规范方言 `/user:<id>` + adapter `commands.syntax`），不做中性 token、不做措辞脱钩；由消费方式划三区（渲染面允许/直读面禁止/原样面禁止），commands 由 link 改为渲染产物（DESIGN §10.3「命令引用」）。可调用性单列为 frontmatter 轴（`model-invocable`）配 lint，不指望语法修复覆盖 S9。方案与迁移路径见 `records/DECISION-2026-10-30-command-refs.md`。
- **2026-12-06**：Claude 侧读已知 URL 改为 `WebFetch` 优先（settings 设 `skipWebFetchPreflight: true`，不再 deny），`web-reader` MCP 只在 `WebFetch` 出错时用；MCP 工具名按 `~/.claude.json` 的 server key 写作 `mcp__web-reader__webReader`，researcher 同时拿到这两个工具。实测、积分对比与复跑办法见 `records/DECISION-2026-12-06-webfetch-domain-check.md`。
- **2026-12-07**：claude 侧搜索工具链加入 `deepseek-search` MCP。`canonical/scripts/deepseek_search_mcp.py` 把 DeepSeek 的 Search、Fetch API 封装成 MCP 工具，经 claude adapter 的 `scripts` 白名单部署；MCP 注册（`~/.claude.json`）与 key（`state/secrets.env` 里的 `DEEPSEEK_API_KEY`）按设备自持、不部署。必须限定来源或日期的查询先于原生 `WebSearch`（实测它不遵守 `allowed_domains`），researcher 拿到 `search` 工具。实测、计费与复跑办法见 `records/DECISION-2026-12-07-deepseek-search-mcp.md`。
