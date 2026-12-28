# DESIGN-PRINCIPLES — 设计原则、harness 如何工作与案例研究

[English](DESIGN-PRINCIPLES.md) | 中文版

harness 背后的设计思想，连同每一处要读的文件一起走读。[README.md](README.md) 是概览与快速开始；[ARCHITECTURE.md](ARCHITECTURE.md) 是系统现状的参考；[DESIGN.md](DESIGN.md) 是第一代引擎的历史设计记录。

§1 陈述六条设计原则，§2 展示 harness 如何工作，§3 给出三个完整案例。

## 1. 设计原则

六条原则。每条都先陈述它回答的问题，再给出回答该问题的规则；§2 展示机制与一次任务的流程，§3 给出三个完整案例。

### 1.1 上下文是有限资源

**问题。** Always-on 文本在每个 agent 的每个会话里都要付成本。harness 把这一层压缩到 agent 做*决定*所需要的内容，把每个决定背后的操作过程移进按需加载的文件。

Tier-1 为 24,378 字节，Tier-2 为 34,829 字节（源文件，2026-12-27 实测）：59% 的 memory 文本只在需要时加载。

**一个底线，一套仪式。** 三个按需模块通过指针到达。它们在 always-on 层的对应物用一句话陈述规则，并说明何时加载其余部分：

| Always-on 底线 | 按需细节 | 加载时机 |
|---|---|---|
| `error-handling.md`：先诊断再改，验证而不是猜 | `error-recovery.md` | 真的在处理一个错误时 |
| `quality-assurance.md`：review 分道来自 staged diff | `review-ceremony.md` | 真的在跑一次 review 或 spec/plan 审批时 |
| `project-conventions.md`：何时需要 spec 或 plan | `planning-artifacts.md` | 真的在写其中之一时 |

另外三个通过 skill 到达，always-on 层同样指过去：entry 的 Task Classification Gate 加载 `workflow-discipline` skill，`session-protocol.md` 指名通往 `subagents.md` 的 `subagent-delegation` 路径，`error-recovery.md` 把跨组件故障交给 `investigation-protocol.md`。

§2.1 展示这样形成的分层，以及同一个切分如何到达四个 agent。

### 1.2 确定性的决策属于代码

**问题。** "重大变更需要 review" 好写难用：*重大* 于是由模型判断，而不同模型在不同语境下判断不同。这道门过去按文件数计数并依赖疑心，于是五个文件的日志提交看起来比一个文件的行为变更更危险。

原则：能从输入直接读出的决策——这里是 staged diff 触及的文件*类型*——交给脚本执行，打印每个文件的分类，并用测试钉死，同一个 diff 永远得到同一个答案。脚本判断不了的不装作能判断：理解留给模型，权威留给用户。这道门在 §3.1 完整走了一遍。同样的手法也用在了指令文本本身（[ARCHITECTURE.md](ARCHITECTURE.md) §4 的"对指令文本的静态检查"）。

### 1.3 独立评审需要独立上下文

"独立" 打包了三件事，而 runtime 可以分别提供：

| | 回答的问题 | 靠什么保证 |
|---|---|---|
| Independent reviewer | 这个 agent 写没写被评审的实现？ | 由谁执行：一个没写过它的 agent |
| Fresh context | 它是否带着所审工作的推理和结论？ | runtime——干净的 subagent 从没有它们开始；做了这项工作的会话的 fork 则带着它们 |
| 显式上下文契约 | 它是否拿到了目标、约束和材料？ | spawn prompt（§2.3） |

第一项和第三项是这个 harness 的责任，它做到了。中间那项不是 spawn prompt 能承诺的：subagent 从空白开始、被给予项目指令、还是继承父会话的上下文，是 agent runtime 的属性。所以 fresh context 被当作需要确立的条件，而不是被假设的事实。必须独立判断的工作永远不会交给做了这项工作的会话的 fork。评审者属于哪种是证据的一部分：implementation review 中，评审者要声明它的上下文里是否持有父对话或变更背后的推理，证据把答案记为 `fresh`（都没有）、`inherited`（有其一——来自会话的 fork 或存下的笔记）或 `unknown`（说不清）。其他常驻上下文——项目自己的指令、用户级配置——不算数：那不是这项工作的推理。`inherited` 不满足 review gate；`unknown` 被记录并且算数。显式契约让评审在哪种情况下都成立：评审者需要的一切都传给它，runtime 另外给了什么无所谓。

由此得出两条规则：

- **独立视角从哪来？** 重大变更由没有写过它的 agent 评审。原则上跨角色：评审者带来的视角与执行者不同。
- **谁评审什么？** 按变更类型——bug fix 给 engineer，新功能给 architect，新组件给两者，跨模块变更给全部三个角色。

**四种评审对象，四种证据。** 各有各的证据，对一个的批准永远不是对另一个的证据：

| 评审 | 判断什么 | 证据存在哪 |
|---|---|---|
| Spec review | 目标与需求 | Spec header |
| Plan review | 实现路径与风险 | Plan header |
| Implementation review | 实际的变更 | Commit message 或对话 |
| Verification | 运行结果与验收证据 | Commit message 或对话 |

一份已批准的 plan 是 implementation review 的输入，不是它的证据：评审者对照目标*和* plan 检查 diff，把每一个对 plan 的偏离都报为 finding。写着 Approved 的 plan header 说明不了代码是否遵循了它。

**评审者模板知道自己无法强制什么。** `reviewer-spawn-template.md` 是评审者唯一的 spawn 模板。它的 verdict 规则把批准锚定在原始目标上——批准必须写明"这达成了[目标]，因为[推理]"；没有锚定目标的推理，签字是空的——并且 spec 的 "Alternatives Considered" 必须写出一个真实被否决的选项及其理由："不如另一个" 不是理由。模板随后明说它的只读约束是"prompt 约束，不是工具限制"：评审者 agent 带着写、改和 Bash 权限。所以约束留在每份评审 prompt 里，每个评审者有自己的 scratch 目录，收回结果后，协调者先对照评审前的快照比较 `git status` 和被评审的路径，然后才信任 verdict。

**文件。** `canonical/principles/memory/review-ceremony.md`（谁评审什么、证据格式）、`quality-assurance.md`（always-on 门）和 `canonical/templates/reviewer-spawn-template.md`。

### 1.4 建议、决定与授权

**问题。** 规则文件通常说要做产出什么，很少说如何 *表达分歧*、何时 *提问*、何时停止提问。留给模型，这些答案会在两种失败模式之间漂移：一个只会执行请求的 agent，或一个每一步都要程序性确认的 agent。这部分 harness 也写了下来，作为 always-on 契约。

**文件。** `canonical/principles/memory/refusal-protocol.md`（契约的归属者）、`knowledge-boundary.md`、`user-profile.md`，以及 `plans/advisory-collaboration.md`——一次完整设计迭代的记录。

**契约，逐问列出。**

| 问题 | 规则 |
|---|---|
| agent 何时应质疑计划？ | 存在有分量的遗漏、隐藏的维护成本、与既有决定的冲突、或有明确收益的替代方案时。给出证据、后果与建议；选择留在用户手里。 |
| 先调查还是先问？ | 先查能查的。只暂停依赖该未知的工作。就绪取决于理解，不取决于交换次数。 |
| 用户接受了这个 trade-off？ | 支持这个选择：不替换成自己偏好的方案，也不重复反对——除非有分量的新证据改变了 trade-off。 |
| 任务中出现新证据？ | 在既定承诺改变之前，按 发现 → 影响 → 建议 → 需要决定 的顺序陈述。 |
| agent 到底知道什么？ | 三级置信度——verified、⚠️ inferred、❓ unverified——外加一张最常诱发自信编造的提问表，每条配着替代它的正确回答。 |
| 何时不需要确认？ | 清楚且已授权的工作直接推进，不需要复述确认，也不需要每步确认。 |
| 关于用户它能"记住"什么？ | Profile 内容来自用户陈述，绝不来自 agent 推断：先提议，确认后再写入。 |

它划出的线：建议既不是拒绝，也不是用偏好目标偷换的许可。用户接受 trade-off 时，支持这个选择而不重复反对；与既有明确决定的冲突，需要用户先裁决。always-on 边界——安全与不可逆或对外可见的操作、commit 和 push 同意、独立评审——不是建议，建议也永远覆盖不了它们。

### 1.5 持久状态活在会话之外

**问题。** 会话结束时上下文随之丢失，而 harness 不是保存它的正确位置：指令被所有项目共享且对外发布，工作状态是个人的且每天都在变。所以这个仓库只放指令。状态住在伴生的数据仓库——*workspace*——里，两者通过一小套契约对接。

**文件。** `canonical/skills/log/SKILL.md`、`canonical/skills/todo/SKILL.md`、`canonical/commands/user/handoff.md`、`canonical/principles/memory/session-protocol.md`。

**这条边界买到了什么。**

| 问题 | 如何解决 |
|---|---|
| 中断后恢复 | session protocol 说明在哪读什么：项目里读 `SESSION-BOOTSTRAP.md`，仓库里读 git 状态。 |
| 长任务跨会话 | `/user:handoff` 把本会话验证了什么、从哪恢复、还开着什么风险写进 `SESSION-BOOTSTRAP.md`，再追加一条带时间戳的 handoff note。重大交接在会话结束前由 PM 和 Researcher 评审。 |
| 工作记录与 git 绑定 | `/log` 每天一个 append-only 文件。commit 命令在提交前追加 `[commit]` 条目，`log-check` 用 git 证据交叉核对条目时间戳。 |
| 在任何设备上判断工作属于哪个 area | 路由跟随工作的归属，不跟随设备。解析器按固定顺序试四个轴：任务自身指明 area 时的显式 `--area`，然后是 workspace 内的路径，然后是（workspace 之外的）仓库 remote，最后才是设备默认 `WORK_AREA_DEFAULT`。契约只在 `/log` skill 里说一次，其他模块指向它。harness 在 build 时把设备默认烘焙进去，`doctor` 对照 area 注册表检查它。 |
| 瞬时上下文 vs. 持久知识 | 会话上下文卸载到文件并按路径引用。持久物按种类分流：决策进 `DECISIONS.md`、坑进 project memory（"绝不存临时状态"）、原始记录进 log——bootstrap 文件保持 100 行以内的索引。 |

两边如何对接——一个脚本、一份注册表、四个路由轴——在 §2.4。

### 1.6 agent 的能力不同

**问题。** 同一套 harness 跑在四个能力不同的 agent 上，而它的指令用同一种口吻描述它们：在一个 agent 上成立的陈述，在另一个上被推翻。

**能力分三层陈述。** "可以 spawn subagent" 不是一句话而是三句，always-on entry 把它们分开，互不抵消。*行为*在每个 agent 上相同：试之前绝不宣称工具不存在。*agent* 决定什么东西可能存在，差异用条件块记录一次——Claude Code 通过 `Agent` 工具带 `subagent_type` spawn；OpenCode 和 DeepSeek Harness 有 `subagent` 工具，DSH 没有 role 参数；Codex CLI 的文档没有描述任何 spawn 调用——custom agent 只在被显式点名请求时运行。尝试不会覆盖已记录的边界。*会话*决定现在有什么：那是要先确立再声明的事实，适用与其他环境事实相同的置信度分级。

差异被记录下来，而不是抹平。只在某个 agent 上成立的规则，写在它所限定的规则旁边，放在 agent 条件块里；投影保不住的东西随投影一起列出（[ARCHITECTURE.md](ARCHITECTURE.md) §3 的"投影保不住什么"）。

## 2. Harness 如何工作

### 2.1 分层指令

```text
entry  (CLAUDE.md / AGENTS.md)
  │
  ├── Tier 1 — always-on，11 个 memory 模块
  │     security · refusal-protocol · quality-assurance · error-handling
  │     git-conventions · project-conventions · session-protocol · identity
  │     user-profile · knowledge-boundary · web-search
  │
  ├── Tier 2 — 按需，6 个 memory 模块
  │     subagents · workflow-discipline · investigation-protocol          经由 skill
  │     error-recovery · review-ceremony · planning-artifacts             经由指针
  │
  └── Task context — 任务需要时加载
        commands · role agents · templates
```

**文件。** `manifest.yaml`（`content.principles.tier1`：加载顺序是 build 输入，不是 entry 里的清单）、`canonical/principles/entry.md`、`canonical/principles/memory/` 和 `canonical/skills/`。

**两条规则维持这个切分不失真。**

- **未加载即未生效。** entry 的优先级链写明："Unloaded Tier-2 rules are NOT in effect — do not reconstruct them from skill descriptions." 一句底线或一条 skill 描述只说明*何时*加载一个模块，永远不能顶替它，所以它可以保持简短而不会变成规则的宽松复本。
- **Skills 是触发器，不是容器。** 三个协议 skill 共享同一个形状：一条说明何时适用的 description、一条让位于项目自身工作流的 yield 规则、一条去读真正持有规则的 memory 模块的指令——"Do not rely on this skill file for the actual rules."

**同一个切分在四个 agent 上。** Claude Code 拿到薄的 `CLAUDE.md`，import 十一个 Tier-1 模块。OpenCode、Codex CLI 和 DeepSeek Harness 拿到 Tier-1 内联的扁平 `AGENTS.md`。按需加载对四个 agent 是同一套机制：memory 目录部署在每个 agent 的 home 下，canonical 文本里写成 `{{ref:principles/memory/<name>.md}}` 的指针在 build 时解析为该 agent 自己的副本——Claude Code 是 `~/.claude/memory/…`，OpenCode 是 `~/.config/opencode/memory/…`，依此类推。

Always-on 层是工作纪律所在：破坏性和对外可见操作的确认门、协作契约（理解什么重要、给建议、把决定留给用户）、从 staged diff 选出的 review 分道、先诊断再改的报错处理、事实声明的置信度分级，以及一个按需加载其余内容的 session protocol。

### 2.2 任务生命周期

一次变更经过固定的节点。每个节点由一个 always-on 模块负责，节点背后的操作只在到达时加载。下表模块名均在 `canonical/principles/memory/` 下。

| 节点 | 发生什么 | 规则在 |
|---|---|---|
| Classify | 任何变更类任务之前：机械工作或一个简单 review 点为 Level 1，一个复杂或 2–3 个 review 点为 Level 2，设计决策、重大未知或 4+ 个 review 点为 Level 3。级别决定准备与验证的深度；它不在每一步加确认门。 | entry 的 Task Classification Gate，`workflow-discipline.md` |
| Understand | 从对话和可核查的事实确立预期结果、约束与主路径。只澄清可能改变目标、路径、成本或风险的未知，只暂停依赖它的那部分工作。 | `refusal-protocol.md` |
| Design and plan | Level 2 合并两者，Level 3 分开。spec 或 plan 在实现前评审，批准记录在 header；跳过文档绝不跳过澄清。 | `project-conventions.md`、`planning-artifacts.md`、`review-ceremony.md` |
| Execute | 改之前取基线检查，改之后跑同等或更强的检查。既定范围内的常规步骤不问自走；检查点上的 Change Brief 报告结果、文件、验证，以及用户真正需要做的决定。 | `workflow-discipline.md`、`quality-assurance.md` |
| On an error | 先诊断再改：命名错误、位置和两个候选原因，以及能区分它们的检查。修复尝试有预算——Level 1 一次，Level 2 和 3 两次——预算用完，agent 停下来，带着完整分析升级，而不是循环重试。 | `error-handling.md`、`error-recovery.md` |
| Review | 分道来自 staged diff。`review` 道需要 fresh-context 评审者对变更本身的 verdict（§1.3、§3.1）。 | `quality-assurance.md`、`review-ceremony.md` |
| Commit | 用户看到 diff 摘要、`lane:` 行和建议的 message，回答 A（提交）、B（提交并 push）或暂缓。commit 条目追加进工作日志：日志在同仓库时随变更一起 stage 并提交——这是 review 之后唯一被放行的路径，并重新分类；日志在另一个仓库时，先提交，条目等那个仓库的下一次 commit。 | `git-conventions.md`、`/user:commit`、`/log` skill |
| Hand off | `/user:handoff` 重写 `SESSION-BOOTSTRAP.md` 并追加 handoff note；重大交接在会话结束前由 PM 和 Researcher 评审。以未提交告终、有待续事项的工作，在日志里记 `[session]` 条目。 | `session-protocol.md`、`subagents.md` |
| 变更范围 | 改变目标、主路径、范围或既定成本/风险的新证据，先回到用户：发现 → 影响 → 建议 → 需要决定。 | `refusal-protocol.md`、`workflow-discipline.md` |

级别只管执行深度。独立评审和 git 同意在各自的规则下保持强制，Level 1 的行为变更也不例外。

### 2.3 Subagent 编排

**问题。** subagent 只能被它被给予的内容信任：一句 "review this" 的 spawn prompt 既没有交出目标，也没有交出约束。"空白开始"也不是 prompt 能默认的，runtime 可能给 subagent 加载项目指令，或 fork 父会话的上下文（§1.3）。一个 persona 说明它是谁——没说明它被告知什么、它可以做什么、它的工作如何被评判。这个 harness 把四件事都规格化，并把第三件——它被告知什么——当作编排者的责任，无论 runtime 额外给什么。

**文件。** `canonical/principles/memory/subagents.md`、`canonical/templates/reviewer-spawn-template.md`、`canonical/agents/`、`canonical/commands/user/consult.md`。

评审者 spawn 模板在 §1.3 里已经投入使用，连同 review 的规则。

| 机制 | 回答的问题 | 规则 |
|---|---|---|
| SCOPE CHECK | 值得委派吗？ | 为了独立视角、可分离的工作或专门语境而委派，并衡量协调成本。复杂任务不自动需要每个角色。 |
| Role definition | 委派给谁？ | 四个角色——architect、engineer、pm、researcher——每个由一条首要承诺、其衍生的标志性行为和反模式定义。 |
| Context passing | subagent 如何拿到所需？ | 每次 spawn 携带任务所需：治理 spec、目标、guardrails。缺失的要素要么补上，要么记录为声明过的 override。 |
| Fresh context | 判断是 subagent 自己的吗？ | fresh context 是 runtime 的条件，需要确立而非假设：subagent 可能被给予项目指令，父会话的 fork 带着它的推理。必须独立判断的工作绝不交给做了这项工作的会话的 fork；implementation review 的证据记录评审者声明持有父对话或变更推理与否：fresh（都没有）、inherited（有其一）或 unknown。 |
| Original objective | 目标如何在转述中存活？ | 目标逐字复制，绝不引用。它把所有 subagent 工作锚定在原始目标上。 |
| Execution guardrails | 范围如何被守住？ | 每个实现任务六条规则：一次一个逻辑变更、范围扩大即停、不做未被要求的事、报告不确定而不是猜。 |
| Escalation | 失败的子任务如何回来？ | 修复预算用完时，subagent 停下来，把完整分析交回协调者：错误、检验过的假设、结果、仍未知的部分。 |

**四个角色，四条承诺。** 每张角色卡建立在一条首要承诺上，配上由它衍生的标志性行为与反模式：

| 角色 | 首要承诺 | 用于 |
|---|---|---|
| `architect` | 服务长期系统健康的连贯设计 | 设计决策、架构评审、trade-off 分析 |
| `engineer` | 解决真实问题的干净、可维护的代码 | 实现、code review、调试 |
| `pm` | 目标清晰、进度可追踪、干系人对齐 | 规划、进度跟踪、组织复杂工作 |
| `researcher` | 行动之前的充分理解 | 调研、codebase 探索、问题调查 |

**一次委派，按序。**

1. 先决定要不要委派（SCOPE CHECK）。
2. 选角色。
3. 对照上下文清单组装 prompt：治理 spec、逐字复制的目标、execution guardrails。必需要素缺失时，要么补上，要么记录为声明过的 override；否则委派被阻止。
4. subagent 在 guardrails 内工作并回报。修复预算用完时，它把完整分析交回协调者而不是循环（Escalation）。

**复制目标，引用其余。** 在长期存在的定义文件里，指向稳定文件优于内联内容："每一次复制都是一项同步义务，而副本确实会漂移"。spawn prompt 是唯一逐字复制目标本身的地方，因为引用需要被追踪和重新解释。文档记载的内联例外是每个角色都持续需要的机制——四个角色文件在 `<!-- shared-section: … (keep in sync) -->` 标记下携带同一条 context-budget 规则。

`/user:consult [persona]` 是单命令形态：它把情况和问题传给角色，把视角带回来。是否采纳其中任何内容，留在用户手里。

### 2.4 Workspace 集成

```text
                      user
                        │
                        ▼
                  coding agent ◀── this repo: the instructions, skills and commands
                        │
        ┌───────────────┼────────────────┐
        ▼               ▼                ▼
   project repo      workspace      agent runtime
        │               │                │
   source code      TODO.md         sessions
   specs, plans     work logs       transcripts
   DECISIONS.md                     native memory
   SESSION-         area routing
     BOOTSTRAP.md
```

这里发布的是：上方箭头上的指令。由 workspace 承载、不发布的是：中间一列。归 agent 所有、harness 绝不触碰的是：右列。

**一个脚本，一份注册表。** 接口在 `/log` skill 里说一次，其他模块引用它：

| 调用 | 返回 |
|---|---|
| `area.py resolve [path] [--area ID]` | 一行 `area=<id> root=<abs> source=…`；`source` 指明是哪个轴决定的 |
| `area.py path root / projects / logs / reports / todo [--area ID] [path]` | 该类目在解析出的 area 内的绝对路径 |
| `area.py list` | 每个注册的 area：`id`、`root`、`remotes` |
| `area.py now` | 时间戳——唯一的时间来源 |
| `area.py log-append` / `area.py log-check` | 写一条条目 / 用 git 核对 `[commit]` 条目 |

`areas.toml` 是注册表：每个 area 一行，含 `id`、`root`、`remotes`。`resolve` 和 `path` 在解析不到 area 时以非零退出，所以悄悄落回一个猜测的 area 不可能发生。

在引擎这一侧，workspace 是软依赖。workspace 路径和设备的默认 area 在 build 时烘焙；`doctor` 把默认值对照注册表检查，缺注册表时打印 `SKIP`——意为未检查——而不是通过或失败；`deploy` 有唯一一步会写到 agent 目录之外——它把设备声明的 area 与用户环境比对，写入之前先问（[ARCHITECTURE.md](ARCHITECTURE.md) §8）。

## 3. 设计案例

三个案例。每个都给出问题、设计与证据；后两个还记录了被否决的替代方案。

### 3.1 提交评审门

**问题，一句话。** "重大变更需要 review" 把 *重大* 留给模型判断，而不同模型在不同语境下判断不同（§1.2）。

**文件。** `canonical/scripts/commit-lane.py`、`canonical/principles/memory/quality-assurance.md`、`canonical/commands/user/commit.md`、`tests/test_commit_lane.py`。

```text
git staged diff
      │
      ▼
commit-lane.py — 对每个 staged 路径分类
      │
      ├── docs · data · housekeeping              → skip
      ├── 只有这些，外加一个未识别类型             → ask
      └── code · config · instruction · test · …  → review
                                                      │
                                                      ▼
                                            独立评审
                                                      │
                                                      ▼
                                            用户同意: A / B / hold
```

**每种工作去它做得最好的地方。**

- **机械判断交给代码。** 分道来自触及文件的*类型*，而类型可以从 diff 读出，所以同一个 diff 永远得到同一个分道，且每个文件的分类都被打印。分类器看路径和 git mode，第一个匹配生效。它问的是*这个变更能否改变行为*：migration 是 `schema`，submodule 指针是依赖变更，指令目录（`memory/`、`skills/`、`commands/`、`rules/`，无论在哪：`.claude/rules/` 也算）里的 markdown 是 `instruction`，因为 prompt 文本即使"只是文本"也改变 agent 行为。只有 `docs`、`data` 和 `housekeeping` 是惰性的。三条规则防止类型变化溜进惰性集合：rename 新旧路径都判，deletion 按文件曾经是什么判，类型变更按它曾是什么和现在是什么判——所以一个变成 symlink 的 Python 文件仍是 `code`，`docs/` 下移除的 submodule 仍是依赖变更。symlink 按它所在的目录判：本仓库自己的 `.claude/skills` 链接决定 agent 加载哪些 skills，所以改指向它是 `instruction`，不是布局。merge commit 被分类时，按它带给第一父提交的内容判——默认清单只列与所有父提交都不同的东西，一个带代码进来的 merge 会读成空。
- **理解留给模型。** 脚本决定的是要不要 review，不是变更好不好。那是 fresh-context 评审者的判断（`review-ceremony.md` 规定谁评审什么）：已批准的 plan 是那次 review 的输入，绝不是替代品。commit message 仍然要读着 diff 写。
- **权威留给用户。** 评审之后，用户看到 diff 摘要、`lane:` 行和建议的 message，回答 A（提交）、B（提交并 push）或暂缓。早先对 plan 说过的"可以"不是 commit 同意。

**它 fail closed，override 留痕。** 脚本跑不起来时，分道是 `review`。未识别的文件类型给 `ask` 而不是猜，除非 diff 里已有别的东西要求 review。分道描述的是那一刻的 index，提交的 diff 必须是被评审的那份：评审之后又 stage 了任何东西，就要回到 staged diff 重新走，而不是把脚本再跑一遍。用户 override 会写进 commit message：`Review skipped: <reason>`；单说"就提交"不算理由。

**顺序本身就是门。** stage，检查 staged diff，取分道，评审，确认 index 未变，提交。两个命令都在评审前对 staged diff 取指纹——对 git 已 stage 内容的哈希：每个路径、它的 mode 和内容——提交前核对，保证提交的 diff 就是被评审的。评审要求的修复要 stage 并从之前的步骤重新走。每个命令允许在评审后再进来一条路径——commit 自己的日志条目、overnight 的 ledger——并像其他文件一样重新分类。`/user:overnight` 在每个阶段走一遍这个顺序，能建专用 worktree 时在 worktree 里，否则在当前 workspace 的新分支上，它靠自己的编辑记录识别本任务的变更：干净的起点证明不了运行期间写入了什么。

**决策逻辑被测试——散文也是。** `tests/test_commit_lane.py` 钉住 36 个分类用例和 9 个分道用例，并用真实 git 仓库核对 rename、mode 和仓库选择规则——包括旧规则判错的两个案例：五个 docs 文件仍是 `skip`，众多 docs 中的一个 code 文件是 `review`。另外两个测试读指令文本本身——文件数判据不得回潜进任何 canonical markdown，且两份门文档都必须指向分类器。

### 3.2 顾问式协作

**问题，一句话。** 规则文件说要做产出什么，很少说如何 *表达分歧*、何时 *提问*、何时停止提问（§1.4）。

§1.4 的规则不是一遍写成的。`plans/advisory-collaboration.md`——创建于 2026-11-05，分类 Level 3，plan 由 PM 和 Architect 批准——是把它们落实的那份 plan，保留下来作为这些规则被检验到什么程度的记录。

**八个场景。** plan 让成品规则走过八种情况——没有明确收益的重写、上下文已充分的任务、坚持原 trade-off 的用户、几轮交换后仍未知的依赖、任务中途的新证据、目标是学习而非产出的工作、用户的纠正、一次跨越安全或发布边界的操作——并记录每种情况下的预期行为。两名评审者 PM 和 Architect 批准了 plan，PM 的完工 review 把八个场景逐一对着最终规则核过。plan 也明说了这些证据的边界："Scenario review is qualitative evidence, not a claim of reliable behavior across deployed models."

**把 plan 当设计记录读。** 它展示了一次迭代的全过程：目标；三个替代方案及各自的否决理由（opt-in 的 advisor skill——因为建议必须在日常对话中可用；只写一段 entry——因为下游规则仍会规定不兼容的行为；移除所有 gate——因为用户的权威建立在真实的安全和发布门上）；被拿掉的东西——交换次数、短任务豁免、每步确认、数值化委派阈值——换上与决策相关的判据；跨模块对齐的十二个文件；以及量化的结果，275 行插入对 568 行删除。本仓库的公开历史从这一版开始，所以像这样的 plan 就是设计演进可见的地方。

### 3.3 DeepSeek Harness 适配

**问题。** 前三个 agent 接受指令、commands、skills 和 role agents 的形态大体相同。DeepSeek Harness 不同。写 plan 时所对的版本（0.2.2-rc.5）只有两个内容入口：用户级 `AGENTS.md` 和文件系统 skills。它没有 markdown 命令目录——slash command 是插件注册的 handler——也没有 markdown agent 定义：agent 是插件的组合，面向模型的 `subagent` 工具不接受 role 参数。它的指令加载器不读 `@import`，每条指令链预算 65,536 字节。

**设计。** 不引入新机制。每种内容映射到两个入口之一，每个差异都声明在 `adapters/dsh/adapter.yaml` 里（adapter 如何把 canonical 内容投影到它的 agent 上是 [ARCHITECTURE.md](ARCHITECTURE.md) §3 的主题）：

| canonical 里 | DeepSeek Harness 上 | 声明为 |
|---|---|---|
| entry 和 11 个 always-on 模块 | 一个扁平 `~/.dsh/AGENTS.md`：65,536 预算中的 28,233 字节（2026-12-27 实测） | `entry.renderer: flat-agents-md` |
| 5 skills | `~/.dsh/skills/<name>/SKILL.md`，原样 | `skills` |
| 14 commands | 14 个 user-invocable skills，`skills/<id>/SKILL.md`；`/user:commit` 变成 `/commit` | `commands.projection: skill`、`ref_style: bare` |
| 4 role agents | 4 个 model-only skills，`skills/role-<id>/SKILL.md`，对 `/` 菜单隐藏 | `agents.projection: role-skill` |

引擎的改动是数据驱动的投影，没有按 agent 名字分支的代码（[ARCHITECTURE.md](ARCHITECTURE.md) §1）。角色靠约定而不是参数到达子级：委派 prompt 以 `Call skill({ name: 'role-<id>' }) and follow it.` 开头。

**保不住的。** plan 记录损失而不是藏起来：

- `/name` 把 skill 正文加载进对话然后继续；它不为立即执行展开一份 prompt。
- `allowed-tools` 和 `argument-hint` 被丢弃。agent 没有等价物，参数在同一条消息里给出。
- `user:` 命名空间被丢弃（`/user:commit` 变成 `/commit`），同名的宿主命令优先。adapter 列出保留名，`doctor` 对撞名直接失败。
- 每次委派多付一次 `skill` 调用，用于加载角色卡。
- 内容只在挂载了 `agent-instructions` 和 `skill-filesystem` 的 preset 里可见：`standard` 和 `ptc` 两者都挂，`minimal` 都不挂。

**被否决的**（plan 的 §6）。一个把每条命令注册成真 slash command 的 DSH 插件包：最接近原语义，但需要完全权限的 bundle 安装，并且把内容仓库变成要安装的插件。完全不部署 commands：损失 14 个入口。角色方面，把角色信息留成 `subagents.md` 里的散文会丢掉标志性行为和反模式；每角色一个 preset 是最原生的形态，但需要一条不存在的 settings-merge 轴，且每个角色重复约 50 行能力清单。

**证据。** `tests/test_dsh_adapter.py` 钉住八条契约，其中包括：产物树没有 `commands/` 或 `agents/` 目录；entry 是指令预算内的单个扁平文件；commands 变成 user-invocable skills、role cards 变成 model-only skills；canonical 的 `/user:<id>` 投影为裸名；产物中出现的每个 DSH 路径都由 build 产出。2026-11-30 的 deploy 向 `~/.dsh` 写入 73 个目标，`status --agent dsh` 停在 73 个 `noop`。那次会话的 live 观察记录：用户全局 `AGENTS.md` 块被注入，会话的 skill 目录列出了四个 `role-*` skills 和三个 model-invocable 命令，没有任何 user-only 的。

仍未验证、并如实记录的：`/name` 如何接收参数、subagent 加载角色卡、大体量 skill 正文在 compaction 压力下如何被裁剪。完整记录连同风险与未决问题在 `plans/dsh-adapter.md`。
