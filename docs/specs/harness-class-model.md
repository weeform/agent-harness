# Harness 类图（按"内容 / 壳 / 编排"三层）

> 设计伴生文档：与 `docs/specs/harness-scope-split.md` 配套。**只描述模型，不含实现。**

> **Status: design companion of the current engine, noted 2026-12-26.** The first part — from
> "一句话架构" to "设计决定" — is the class model `bin/harness/` was built against, as of
> 2026-11-02: content is read-only, the shell speaks each agent's dialect, orchestration owns the
> order, and there is a single write path. It describes the model rather than the implementation
> and was not extended for modules added later; for the system as implemented, read
> [ARCHITECTURE.md](../../ARCHITECTURE.md).
>
> From "三类表达 + 字节验证结果" to the end it is the implementation log of that day —
> measurements, module progress and contracts — kept as written. One statement in it did not
> hold: "`cfg.py` 不退役" was the plan on 2026-11-02; that engine was retired the next day.

## 一句话架构

**内容只读、壳管方言、编排管顺序；写端只有一个。**

```mermaid
classDiagram
    direction TB

    class Artifact {
        +path: Path
        +axis: content|settings
        +sha256: str
        +agent: str
    }

    %% ---------- L0 内容层：agent 无关，只读 ----------
    class ContentSource {
        +root: Path
        +read(path) Document
    }
    class Document {
        +path: Path
        +frontmatter: OrderedMap
        +sections: Section[]
        +slots: SlotDecl[]
        +refs: Reference[]
    }
    class Section {
        +id: str
        +title: str
        +body: str
    }
    class SlotDecl {
        +name: str
        +kind: scalar|function
        +required: bool
    }
    class Reference {
        +kind: command|doc|memory
        +target: str
    }

    %% ---------- L1 壳层：唯一知道 agent 差异的地方 ----------
    class HarnessShell {
        +agent_id: str
        +frontmatter: FrontmatterPolicy
        +sections: SectionPolicy
        +bindings: SlotBindings
        +render(doc) Artifact
    }
    class FrontmatterPolicy {
        +rules: Rule[]
        +apply(fm) OrderedMap
    }
    class SectionPolicy {
        +rules: SectionRule[]
        +select(doc) Section[]
    }
    class SlotBindings {
        +scalars: Map
        +functions: Map
        +fill(doc) Document
    }

    %% ---------- L2 编排层：只排序与调度 ----------
    class HarnessGraph {
        +units: LeafUnit[]
        +composites: CompositeDoc[]
        +edges: Reference→depends_on
        +leaves() Unit[]
        +peel(u) void
    }
    class LeafUnit {
        +id: str
        +kind: command|agent|skill|setting|script
        +source: Path
        +dest: Dest
    }
    class CompositeDoc {
        +id: str
        +order: SectionRef[]
        +dest: Dest
    }
    class DeploymentPlan {
        +steps: Step[]
    }
    class Deployer {
        +plan(graph, shells) DeploymentPlan
        +apply(plan) void
    }

    %% ---------- L3 端口：唯一碰磁盘的一层 ----------
    class Repository {
        <<interface>>
        +read(p) bytes
        +write(p, b) void
    }
    class DeviceFS {
        <<interface>>
        +stat(p)
        +link(d, s)
        +copy(d, s)
        +park(p) Path
    }

    ContentSource ..> Document : parse
    Document *-- Section
    Document *-- SlotDecl
    Document *-- Reference
    SlotBindings ..> Document : fill slots
    HarnessShell --> FrontmatterPolicy
    HarnessShell --> SectionPolicy
    HarnessShell --> SlotBindings
    HarnessShell ..> Artifact : render
    Reference ..> HarnessGraph : 推导依赖边
    HarnessGraph o-- LeafUnit
    HarnessGraph o-- CompositeDoc
    CompositeDoc ..> HarnessShell : 逐 section 渲染
    Deployer ..> HarnessGraph : 读拓扑序
    Deployer ..> DeploymentPlan : 生成
    Deployer --> Repository
    Deployer --> DeviceFS
```

## 每个类负责什么

| 类 | 唯一职责 | 拥有的状态 | 不变量 |
|---|---|---|---|
| `Artifact` | 一次渲染的产物（内存中的文件） | path / axis / hash | content 轴产物不含 device 值与密钥 |
| `ContentSource` | 按路径读 canonical 内容 | `root` | **只读**；不缓存身份，只缓存内容 |
| `Document` | 一个文档的**结构**（不是字符串） | frontmatter / sections / slots / refs | 保留 frontmatter 键序；槽位必须声明 |
| `Section` | 文档中的一段 | id / title / body | id 稳定；**切分必须 fence-aware**（围栏内的 `#` 不算标题） |
| `SlotDecl` | 一项差异的**契约** | name / kind / required | 壳只能填已声明的槽；未填 → 硬错 |
| `Reference` | 文档对其他单元的引用 | kind / target | 引用目标必须存在（用于建边 + 校验） |
| `HarnessShell` | **唯一**的 agent 方言持有者 | 3 个策略 + agent_id | 内部无 `if agent ==`；差异 100% 在策略数据里 |
| `FrontmatterPolicy` | key 级映射 | 有序规则集 | **原位映射**（键序不变），否则制造假 diff |
| `SectionPolicy` | 段落级取舍 | keep/drop/rename/inline/import | 被 drop 的段落不得出现在产物里 |
| `SlotBindings` | 标量值 + 函数实现 | scalars / functions | 只能填 `Document.slots` 声明的名字 |
| `HarnessGraph` | 依赖排序（叶子优先） | units / composites / edges | 无环；叶子单元无边 |
| `LeafUnit` | 一个独立部署单元 | kind / source / dest | 不依赖其他单元 |
| `CompositeDoc` | 一个**组合**产物（AGENTS.md / CLAUDE.md） | 有序 section 列表 | 顺序来自 `manifest.yaml` 的 `content.principles.tier1`，不来自文件名，也不来自 entry 正文 |
| `DeploymentPlan` | 待执行的步骤清单 | steps | 可离线生成、可离线断言（不碰磁盘） |
| `Deployer` | **唯一**写 live 目录者 | 无 | 只执行 plan；park 而非删除 |
| `Repository` / `DeviceFS` | IO 边界 | — | 其余所有类都不 import 文件系统 |

## 两条调用链

**叶子单元（command / agent / skill / setting / script）**
```
ContentSource.read → Document → SlotBindings.fill → HarnessShell.render → Artifact
   ↓
HarnessGraph.leaves() → Deployer.plan() → DeploymentPlan → Deployer.apply() → DeviceFS
```

**组合产物（AGENTS.md / CLAUDE.md）**
```
CompositeDoc.order → [Section] → SectionPolicy.select（claude: 转 @import / opencode: inline）
   → 拼成一个 Artifact → 同上后半段
```

## 与你原方案的 5 处差异（有意为之）

| # | 你的写法 | 这里改成 | 原因 |
|---|---|---|---|
| 1 | `claude_harness_obj` / `opencode_harness_obj` 两个类 | 一个 `HarnessShell` + 两个配置实例 | 两个类 = 方言逻辑写两遍，改一处漏一处 |
| 2 | content 对象持有 path 且提供 read/**write** | `ContentSource.read()` 只读；写只在 `Deployer` | canonical 在部署期必须只读，否则 harness 会改仓库（T4） |
| 3 | 每个文件一个 `*_content` 类（如 `Bootstrap_content`） | `Document` + path 作参数 | 每文件一个类没有行为差异，只会退化成模板代码 |
| 4 | 「通配符」自由替换 | `SlotDecl` 声明契约，壳只许填 | 否则改名漏改会把 `{{x}}` 直接渲进 live 文件（H1） |
| 5 | 所有单元都建依赖图 | 只有 `CompositeDoc` 有边，`LeafUnit` 无边 | 叶子之间无依赖，建图只增加"为什么这个先于那个"的调试成本（H3） |

> 若你坚持第 5 条要全量依赖图，把它做成 `HarnessGraph` 的开关即可 —— 模型已留位（`edges` 为空即为扁列表）。

## 设计决定（2026-11-02 冻结）

| # | 决定 | 理由 | 状态 |
|---|---|---|---|
| D1 | 只有一个 `HarnessShell` 类，`claude` / `opencode` 是它的**两个配置实例** | 两个类 = 方言逻辑写两遍，改一处漏一处 | ✅ 已确认 |
| D2 | `ContentSource.read()` **只读**；写只发生在 `Deployer` | canonical 在部署期必须只读，否则 harness 会改仓库（T4） | ✅ 已确认 |
| D3 | 只有 `CompositeDoc` 有依赖边，`LeafUnit` 无边 | 叶子之间无依赖；建图只增加"为什么这个先于那个"的调试成本 | ✅ 已确认 |
| D4 | `Conditional` 的语法是可替换前端（注释标记 → 容器语法只换解析器） | 节点模型与壳侧策略不受语法影响 | ✅ 已确认 |
| D5 | `Section.id`：标题派生 slug + 策略引用处必须显式锚点 + 解析不到即硬错 | 中文标题回落 `section-<n>` | ✅ 已确认 |
| **D6** | **settings 轴（网关/模型/环境）移出本仓库管理范围**；本仓库只负责 harness 内容 | 2026-11-02 用户决定；同一目标只能有一个所有者 | ✅ 已确认 |

**D5 提案（待确认）**：默认用标题派生的 slug（`## Memory Module Registry` → `memory-module-registry`），**只对被 SectionPolicy 引用的段落**要求显式锚点（标题行紧随 `<!-- section:xxx -->` 或标题后缀 `{#xxx}`）。校验规则：策略引用的 id 解析不到 → **硬错**（不许静默失效）。

- 好处：83 个文件保持干净；标题改名只在"被策略引用"时才会失败，且失败是**响亮**的。
- 备选：全部显式锚点（最稳，但每个标题都要加标记，噪声大）。
- **补充（2026-11-02 实测）**：中文/非 ASCII 标题派生不出 slug，回落为 `section-<序号>`（`overnight/SKILL.md` 就是这种）；被策略引用时同样要求显式锚点。

## 三类表达 + 字节验证结果（2026-11-02）

| 机制 | 数据 | Claude 策略 | OpenCode 策略 | 字节复现 |
|---|---|---|---|---|
| 标量/函数槽位 | `SlotRef(command_ref)` | `/user:{id}` | `/{id}` | ✅ `bootstrap-project.md` 双 agent 一致 |
| 常量槽位 | `SlotRef(ref)` / `SlotRef(env)` / `SlotRef(home)` | 资产路径（`home` 前缀 + 部署相对路径）/ 设备值（build 时烘死）/ 本 agent 根 | 同左（值由 adapter 决定） | ✅ 同一源可出两套路径：`{{ref:skills/x/y.md}}`、`{{env:WORKSPACE}}`、`{{home}}/cache` |
| frontmatter 策略 | 中性键 `model_invocable` / `tools` | rename + invert / `allowed-tools` | drop / drop | ✅ 同上（**原位映射**，键序不变） |
| 段落策略 | `Section[]` + Tier-1 顺序（`manifest.yaml`） | **import**：`@./memory/<n>.md` × 11 | **inline**：entry + 11 模块以 `\n\n---\n\n` 连接 | ✅ `build/AGENTS.md` 44381B、`claude-entry` 5751B 均字节一致 |

**段落策略的两条形式化公式**（等价于现有 renderer）：

```
tier1     = manifest.content.principles.tier1          # 唯一来源；entry 里不再有清单
opencode: join([entry] + [memory_module × tier1], "\n\n---\n\n") + "\n"
claude:   entry + "\n\n" + "\n".join("@./memory/<n>.md" for n in tier1) + "\n"
```

**验证中发现的两条硬约束（必须进契约）**：

1. **段落切分必须 fence-aware**。12 个文件里 **2 个** 在围栏代码块内含 `#` 行 —— 朴素按标题切分会切碎内容。切分无损性实测：12/12 文件 `"".join(sections) == 原文`。
2. **条件块移除后必须归一化空行**（`\n{3,}` → `\n\n`）。我第一版漏了这步，两个产物各多 2 字节 —— 这类"看似无关却决定字节等价"的细节，正是必须写进契约而不是靠实现记忆的东西。

**`Conditional` 的语法是可替换前端**：节点模型（`Conditional(agents, children)`）与壳侧 `filter_conditionals` 不受语法影响。今天是 `<!-- agent:x -->` 行锚注释；将来若换 `:::agent x` 容器语法，只替换解析前端，模型与策略一行不动。


## 决定 D7 / D8（2026-11-02 晚，已落地）

| # | 决定 | 含义 |
|---|---|---|
| **D7** | **deploy = 纯复制**；`build/` 不入库（gitignored），review 走 `harness diff` | 一 rel 路径两根：`build/<agent>/<rel>` ↔ `<home_dir>/<rel>`；不再有 symlink/junction；live 是 build 的快照 |
| **D8** | **命令命名空间**：`canonical/commands/user/x.md`；claude 保留目录（`/user:x`），opencode 压成 `user-x.md`（`/user-x`） | adapter 两个键：`path_style: nested|flat`、`ref_sep: ":"|"-"`；引用投影靠 `SlotRef(command_ref="user:x")` |

配套的四个硬机制（都有测试）：

1. **构建指纹闸**：`build/.fingerprint.json`；改了 canonical/adapters/vars 没 rebuild → `deploy` 拒绝（`--force` 可越过）。
2. **三方判漂移**：`Observed.actual_hash`（live 实测）+ `recorded_hash`（ledger）+ `desired_hash`（build）→ 决定 noop / park-deploy。
3. **一次性迁移开关**：`--park-links`（挡路的链接/junction）、`--park-unmanaged`（接管 legacy 实体）、`--park-orphans`（build 不再产出的文件），全部 park 不删除。
4. **所有权白名单**：adapter 的 `entries`（哪些顶层目録归我们）+ `ignore_orphans`（设备级内容永不清理）。

### 迁移结果（2026-11-02 本机）

| agent | 目标数 | diff | status | 链接数 |
|---|---|---|---|---|
| claude | 53 | `{same: 53}` | `{noop: 53}` | 0 |
| opencode | 24 | `{same: 24}` | `{noop: 24}` | 0 |

## 模块进度

| 模块 | 内容 | 状态 | 验收 |
|---|---|---|---|
| **M1** | `harness.document` — 内容解析层（`Document` / `Section` / `SlotDecl` / `InlineNode`）+ `inspect_document.py` 只读检查器 | ✅ 完成（2026-11-02） | 14 条契约测试；全量 `pytest tests` 86 passed；**70/70 canonical md 解析无损**；未接入 `cfg.py`（纯增量，零行为变化） |
| **M2** | `harness.shell` — `FrontmatterPolicy` / `SlotBindings` / `SectionMode` / `HarnessShell` + `shell_from_adapter()` | ✅ 完成（2026-11-02） | 8 条契约测试；全量 94 passed；**commands 32/32、组合产物 2/2 字节一致**；agents 0/8（overlay + YAML 折叠，见 M2c） |
| **M2c** | `AgentPolicy` — overlay 注入（`tools`/`model`/`mode`）+ 决定 **(b) 不折行** | ✅ 完成（2026-11-02） | 12 条契约测试；agents **8/8 字节一致（模折叠）**；全量 106 passed；代价 = 8 文件共 24 行一次性 cosmetic diff |
| **M3** | `harness.planner` — `Target` / `Observed` / `Action` + `plan()` 判定表 | ✅ 完成（2026-11-02） | 12 条契约测试；全量 118 passed；**本机真实状态回放 25/25 noop**，与 `cfg migrate --dry-run` 一致 |

### M1 契约（实现在 `bin/harness/document.py`，测试在 `tests/test_document.py`）

| 契约 | 断言 | 测试 |
|---|---|---|
| C1 无损 | `parse(text).to_text() == text`，12 个真实文件全部成立 | `test_c1_roundtrip_is_lossless_on_real_files` |
| C2 fence-aware | 围栏内的 `#` 不切段 | `test_c2_headings_inside_fences_do_not_split_sections` |
| C3 id 规则 | 标题 slug / `{#id}` / `<!-- section:id -->`；重复 id 报错 | `test_c3_*` |
| C4 槽声明 | `slots:` 解析；未知 kind 报错 | `test_c4_*` |
| C5 条件块 | 解析期保留两支；嵌套/未闭合/多余闭合/近似标记报错 | `test_c5_*`（5 条） |
| C6 槽引用 | `/user:<id>` → `command_ref`，**围栏内也识别** | `test_c6_*` |
| C7 严格模式 | 声明了 `slots:` 才校验未声明引用（兼容现状） | `test_c7_*` |

实现过程中被契约测试抓住的两个缺陷（说明"先写测试"有效）：

1. 无标题文档（只有前导文本）被当成错误 → 增加 `preamble` 段。
2. 围栏节点入树前**忘了 flush 缓冲**，导致段内文本节点排到围栏之后（顺序错）→ 补 `flush()`。

### M2 覆盖结果（2026-11-02）

| 内容类型 | 覆盖 | 说明 |
|---|---|---|
| commands（16 × 2 agent） | **32/32 字节一致** | 规则来自 `adapter.yaml`（syntax / allow / transform），无硬编码 |
| 组合产物（AGENTS.md / claude-entry） | **2/2 字节一致** | `inline` vs `import` 由 `SectionMode` 决定，`AGENTS_MD_TARGET` 常量在模型里已无位置 |
| agents（4 × 2 agent） | 0/8 | 不是方言规则，是**渲染器行为**：① overlay 注入 `tools`/`model`/`mode`；② `description` 被 YAML serializer 按 80 列**折行** |

agent 决策（**已定 (b)**，2026-11-02）：

- (a) 复现折叠 —— 已否决：与现有产物 100% 一致，但依赖 `yaml.safe_dump` 的宽度行为（脆）。
- **(b) 一次性归一化 —— 采用**：描述不折行。已实测代价 = **8 个文件共 24 行**（每个 agent 3 行：折行还原成一行），换掉对 serializer 宽度的依赖。

### 实现中新增的两条语义（覆盖测试逼出来的）

1. 保留的条件块与其前后内容之间**恰好一个空行**（不是零、也不是两个）——我的第一版两种都试过，靠 32/32 覆盖测试才收敛。
2. 条件块内的内容要**去掉首尾空行**后再参与拼接，否则块边界会多出空行。

### M3 真实状态回放（2026-11-02，本机）

| 目标集合 | planner 判定 | 与现有引擎对比 |
|---|---|---|
| `opencode` 25 个已接管目标 | **25/25 `noop`** | 与 `cfg migrate --dry-run` 的 `{'noop': 25}` 完全一致 |
| `~/.claude` 4 个 legacy 实体目录 | **4/4 `ask`** | 引擎会 `REFUSED` 16 项、且对 `weekly-report` **park+deploy**；新模型改为**问人**（R1 状态 4，这是有意的语义收紧） |

回放暴露并修掉的一个真缺陷（单元测试没抓到）：

- **Windows 扩展前缀**：`os.readlink()` 返回 `\\?\C:\...`，与 `C:/...` 字符串不等 → 所有链接被误判为 `relink`。已归一化，并补了契约测试 P10。
- **调用方契约**：目录 junction 的 `is_symlink()` 为 False，必须同时用 `is_junction()` 判断 —— 这条要写进 M5 `StatusInspector` 的契约。

### M5 契约（实现在 `bin/harness/inspector.py`）

| 契约 | 断言 |
|---|---|
| S1 不存在不猜测 | `Observed` 保持"无信息"，不补默认值 |
| S2 事实原样 | `link_target` 原样返回（含 Windows 扩展前缀）——归一化是 `planner` 的职责 |
| S3 junction 也是链接 | `is_symlink()` 为 False 的目录链接必须算 `is_link=True` |
| S4 副本出实测 hash | 与 ledger 的 `sha` 可比 |
| S5 `managed` 只来自 ledger | 本层不猜"是不是我们部署的" |
| S6 `foreign_entries` 排序稳定 | **排序由 inspector 负责**，不得依赖文件系统遍历顺序（真实 fs 与替身顺序不同，测试抓到） |
| S7 `skipped` 由调用方传入 | 不做推断 |
| S8 纯读 | 替身记录所有调用，断言零写操作 |
| S9 确定性 | 同输入两次结果相等 |
| S10 真机冒烟 | tmp 目录 hash / absent 判定 |

端到端回放（M5 观测 → M3 判定）：`opencode` 25 个目标 **25/25 noop**，与引擎 `--dry-run` 一致。

### M6 契约（`bin/harness/executor.py`）

| 契约 | 断言 |
|---|---|
| E1 noop/commit 不写 | `changed == ()` |
| E2 **ask 拒绝且不动目标** | 内容与 mtime 不变，park 目录都不创建 |
| E3 deploy(link) | 建链接后 M5→M3 判定为 `noop` |
| E4 relink | 错误链接被替换（先移除链接本体，不动目标内容） |
| E5 park-deploy | 旧内容**移动**到 `parked/<stamp>/`，仍可读；新内容就位 |
| E6 幂等 | apply 后再 plan = `noop` |
| E7 父目录 | 自动创建 |
| E8 deploy(copy) | 落地 hash 与源一致，复跑 noop |

实现要点：目录链接在 Windows 用 `_winapi.CreateJunction`（无需提权）；文件用 symlink；`remove_link()` 对 junction 用 `os.rmdir`（只拆链接，不碰目标内容）；跨卷 park 用 `shutil.move` 兜底。

### 决定 (b) 收窄后的实际状态（2026-11-02，D6）

`settings` 出范围后，(b) 的"旧引擎读不懂新格式"不再是即时风险：

- **新链条不写 ledger**（只读；`--record` 才迁移，且迁移后旧引擎读不了 —— 明确的门）。
- 因此 `state/deploy-manifest.json` **仍是 schema 1**（实测），新旧并存。
- **`cfg.py` 不退役**：它是 settings 轴（`opencode.json` / `agent-env.json` / claude 三个网关变体）的唯一所有者。harness 覆盖 23 个 content 目标，cfg 覆盖 2 个 settings 目标，互不重叠。

新增不变量 **I9：每个目标恰好一个所有者**（harness content ∪ cfg settings，交集为空）。

### 决定 (b) 的原始后果（保留作为背景）

新 ledger 格式 schema 2，**旧 `cfg.py` 读不懂**。因此顺序被锁死：

1. 先完成 content 轴的 CLI 接线（M7b）；
2. 过两道闸（dry-run 逐行对齐 / 真实 apply 0 变更）；
3. **最后**才迁移真实 `state/deploy-manifest.json`（`save(backup=True)` 留 `.bak`，可回退）；
4. settings 轴仍归旧引擎，直到 M8 把 `${vars}` / `${secrets}` 渲染搬过来。

### 闸 1 结果（2026-11-02，同一台机）

| 命令 | 结果 |
|---|---|
| `cfg migrate opencode --dry-run`（旧引擎） | `summary: {'noop': 25}` |
| `harness status --agent opencode`（新链路） | `summary: {'noop': 25}` ✅ |
| `cfg migrate --dry-run`（旧引擎，裸跑两 agent） | `{'noop': 25, 'refused': 16, 'planned-park': 1, 'planned-deploy': 16}` |
| `harness status --agent claude`（新链路） | `{'ask': 15, 'deploy': 16}` — 未接管目录改为**问人**，不再 park `weekly-report` |

### 闸 2 结果（2026-11-02，本机）

```
harness deploy --agent opencode --apply
→ changes: 0 | parked: 0 | asked: 0 | total: 25      exit 0
```

`git status` 与所有 live 目标均未变。裸跑 `deploy --apply` → `exit 2`（R3 硬规则）。

新链路的一条有意差异：**`deploy` 不再顺带渲染**（旧引擎 `cmd_migrate` 总是先 `do_render`，这正是"部署 opencode 被 claude 凭证挡住"的成因）。现在流程是 `render` → `deploy` 两步，各自可单独验证。

## 下一步

1. **D5 已冻结**（标题派生 slug + 策略引用处必须显式锚点 + 解析不到即硬错）。
2. M1 完成；进 **M2：`harness.shell`**（`FrontmatterPolicy` / `SectionPolicy` / `SlotBindings`），验收仍是**字节复现**三类产物。
