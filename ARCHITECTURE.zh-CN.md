# ARCHITECTURE — 系统现状（中文版）

[English](ARCHITECTURE.md) | 中文版

本文描述当前系统，逐条对照 `bin/harness/` 代码核实。它是"系统是什么"的参考。[DESIGN.md](DESIGN.md)（英文版 [DESIGN.en.md](DESIGN.en.md)）是第一代引擎的历史设计记录：读它是为了理解决策*为什么*这样定。[DESIGN-PRINCIPLES.md](DESIGN-PRINCIPLES.md)（中文版 [DESIGN-PRINCIPLES.zh-CN.md](DESIGN-PRINCIPLES.zh-CN.md)）走读各条设计思想，并指明每条该读哪些文件；[README](README.md) 是概览与快速开始。

对照工作树核实的日期是 2026-12-27。文中的计数——文件、命令、测试、字节数——都是那一天的数字；规则才是打算长期成立的部分。

本仓库的可部署侧。仓库*自己的* harness——配置"在本仓库上工作的 agent 会话"的点前缀目录——永不部署；由 [AGENTS.md](AGENTS.md) 描述。

## 1. 系统的形状

```text
canonical/                 agent 无关的内容——规则唯一的书写处
  principles/              entry.md + memory/（17 个模块）
  skills/（5）  commands/user/（14）  agents/（4）
  templates/  scripts/
        │
        │   manifest.yaml          agent 注册表；always-on 加载顺序
        │   adapters/<agent>/      adapter.yaml（+ overlays、模板）：每个 agent 的差异
        │   vars.yaml              共享的非秘密变量
        ▼
bin/harness/  ── build ──▶   build/<agent>/      agent 收到的完整树
        │                                        gitignored、随机器不同、带指纹
        └── deploy（复制）──▶  ~/.claude  ~/.config/opencode  ~/.codex  ~/.dsh
```

三个决定固定了这个形状：

- **一个相对路径，两个根。** `build/<agent>/<rel>` 变成 `<home_dir>/<rel>`。`deploy` 从不读 `canonical/`，在 `build/` 里评审到的就是落地的内容。
- **规则来自数据。** agent 之间的差异写在 `adapter.yaml` 里。引擎没有 `if agent == …` 分支，也没有 agent 名字表：它按 adapter 键分支（`agents_format`、`projection`、`renderer`）。agent 名字出现在它的注释和消息里，不出现在它的决策里。
- **唯一的写路径。** 只有 `executor.py` 写 live 目录，而且只按 plan 写。

引擎是一个 Python 包（3.11+；唯一第三方依赖 PyYAML）：

| 层 | 模块 | 职责 |
|---|---|---|
| Content（L0） | `document.py` | 把 markdown 解析成节点模型。只读；不知道任何 agent |
| | `inspect_document.py` | 打印 `document.py` 在一个文件里看到的东西：frontmatter、章节、节点、槽位、条件块。只读 |
| Dialect（L1） | `shell.py` | 依据 adapter 数据，把 `Document` 变成一个 agent 的字节 |
| | `lint.py` | 对指令文本的静态检查（§4） |
| Orchestration（L2） | `renderer.py` | `build_tree`：canonical + adapters → `build/<agent>/`。纯函数；什么都不写 |
| | `fingerprint.py` | 对 build 输入和它写的文件做哈希；判断一次 build 是否过期 |
| | `inspector.py` | 观察 live 树。只读。持有引擎唯一的一个链接判别（`is_link`）和唯一的一次树遍历（`walk_tree`，`list_tree` 建立在它上面）：链接在它自己的路径上被点名，遍历绝不走进链接；diff、指纹、目标清单、build 前的门和 build 的 prune 都经由它们读树，executor 共享同一个判别 |
| | `planner.py` | 观察到的状态 → 每个目的地一个动作。纯函数 |
| | `executor.py` | 执行一个动作。park，从不删除 |
| | `ledger.py` | `state/deploy-manifest.json` |
| | `diff.py` | build ↔ live 比较。只读 |
| | `doctor.py` | 预检 |
| | `device_env.py`、`areas.py` | 设备 area 的环境步骤；读取 workspace 注册表 |
| Wiring（L3） | `cli.py` | 参数、exit code、各道门的顺序 |

`docs/specs/harness-class-model.md` 是这些分层所依据的类模型。

引擎从 `manifest.yaml` 读取 `agents`，以及 `content` 下的 `principles.entry`、`principles.memory_dir`、`principles.tier1`、`skills_dir`、`commands_dir`、`agents_dir` 和 `support`。其余是给人看的清单。agent 注册表有第五个条目 `workbuddy`，已停用且没有 adapter：它让那次延后保持可见，没有任何代码读它。

引擎从 `adapter.yaml` 读取 `home_dir`、`targets[].entries`、`ignore_orphans`、`entry`、`commands`、`agents`、`agents_format`、`skills`、`support`、`scripts` 和 `plugins`。`settings` 块不被读取——这个引擎不部署 settings——`detect`、`install`、`verify` 和 `notes` 是文档。

## 2. 流水线与 CLI

| 命令 | 读 | 写 | exit code |
|---|---|---|---|
| `build`（`render` 的别名） | `canonical/`、`adapters/`、`manifest.yaml`、`vars.yaml`、设备值 | `build/<agent>/`、`build/.fingerprint.json` | 0；build 被拒时 2 |
| `doctor` | 源、`build/`、workspace 注册表（软） | 无 | 全部检查通过 0，否则 1 |
| `deploy --agent A --dry-run` | `build/`、live、ledger | 无 | 0；被拒时 2 |
| `deploy --agent A --apply --record` | 同上 | 一个 live 目录、ledger、`state/parked/`，以及设备 area 步骤里的用户环境（§8） | 跑到最后 0；被拒时 2 |
| `status [--agent A] [--json]` | `build/`、live、ledger | 无 | 每个目的地都是 `noop`、没有要 plan 的东西、且没有链接挡在目的地路径上时 0；某个目的地需要处理、或存在这种链接时 1——链接此时会在 stderr 上被点名；被拒时 2：未知 agent、adapter 没有 `home_dir`、被点名 agent 的 build 树持有链接或读不了。`--json` 时输出就是 plan 的 JSON，别无其他 |
| `diff [--agent A]` | `build/<agent>/`、live | 无 | 有发现 0，无发现 1，被拒 2 |

每个接受 `--agent` 的命令都可以重复该参数；`doctor` 不接受。下文的 `harness` 代表 `python bin/harness/cli.py`。

**`build`**，按顺序：

1. 解析设备值，并连同来源一起打印（`device: NAME=value (source)`）。
2. 对源跑一遍静态检查（§4）。失败则打印 `build refused: …`，以 2 退出，什么都不写。
3. 渲染每个 agent 的完整树：commands、agents 和 entry，然后 memory、skills 和 support assets（§3）。
4. 读它即将写入的树，不跟随任何链接，且读全。树的根、顶层、或正在构建的 agent 之下出现链接——symlink 或 junction——即拒绝 build：后两步会穿过它起作用。读不了的目录同理——树的根，或正在构建的 agent 之下的——因为没看到的东西无法担保。dry run 同样被拒。
5. 只写内容变化了的文件，UTF-8、LF。
6. 删除 `build/` 下 build 不再产出的文件——绝不动 live 里的任何东西——并写指纹，记录输入与刚写的文件（§5）。在 `build/<agent>/` 下，删除按步骤 4 的遍历读树——链接既不被删除也不被进入，agent 被清空的目录保留自己的根；顶层只清理残留文件，且有步骤 4 的门把关。

`--dry-run` 打印将要变化的文件，什么都不写。`--out DIR` 把渲染放到别处供检查，不动仓库自己的 `build/`：那棵树既不被 prune 也不被重新担保，所以指纹不可能从不曾 build 的树上借走。`DIR` 落在哪里按解析后的位置判断，不按拼写。如果它就是仓库本身——绝对路径、相对路径或指向它的链接都算——那就是一次普通 build：树被 prune、指纹跟着它，从而经 `--out` 的重写不能让旧指纹继续为用其他输入 build 出的文件背书。如果落进仓库自己的 `build/` 里面，build 以 exit 2 拒绝，因为落在那里的东西永远没人 prune、没人担保。

步骤 4 把 build 关在它自己的树里。build 写进这棵树并 prune 它，而穿过链接，写入会落到链接指向的地方，prune 会从那里删。在一台曾经以 junction 部署的设备上，遗留在 `build/<agent>/` 下的一个 junction 指向另一个目录，一次普通 build 删掉了它背后的文件（2026-12-26）。从那以后一条规则贯穿引擎：**链接是叶子**。`inspector.walk_tree` 是引擎对 `build/` 和 live 中受管条目的唯一遍历，`list_tree` 建立在它上面：两者都在链接自己的路径上点名它，不列它背后的任何东西。目标清单、指纹、prune 和孤儿扫描都经由它们读树。因为目标清单停在链接上，`deploy` 和 `status` 拒绝持有链接的 agent 的树：由它做出的 plan 或报告会无声地漏掉条目。读不了的目录在命令有业务的地方同样被拒——树的根，和它点名的 agent 的树——但顶层两者之间不拒，那里只有 build 的残留清理。

这条规则有两个从句：`build/` 里、或 live 中受管条目里，任何东西都不经由链接列出；`build/` 里任何东西都不经由链接写入。在 live 里，目的地路径上的链接先被 park，没有 `--park-links` 时 deploy 被拒绝。树本身坐在哪里是用户的摆放，按给定事实接受：`canonical/` 或 `adapters/` 下坐在链接后面的 build 输入，穿过链接读取；本身就是链接的 live 根，穿过链接写入；经链接到达的 `--out` 目录同理。有一处比较刻意只读：build 点名的文件，在 live 里穿过其上方的链接来比较（§5）。

**`deploy`** 是唯一写 live 目录的命令。它在以下情况拒绝——exit 2：

1. `--dry-run` 和 `--apply` 同时给出。
2. 没给 `--agent`。
3. `--dry-run` 和 `--apply` 都没给。
4. 设备 area 步骤无法完成（§8）——除非给了 `--no-env`。
5. build 过期（§5）——除非给了 `--force`。被请求 agent 的树下有链接，本身即被拒；树下有读不了的目录同理。`--force` 对两者都不例外：build 会拒绝这样的树，而一次枚举过它的 deploy 会无声地把整个条目留在 live 外。
6. adapter 没有 `home_dir`，或 agent 未知。
7. build 没有为该 agent 产出任何目标。
8. live 根与目的地之间有链接或 junction——除非给了 `--park-links`，因为穿过它复制会写进链接的目标。dry run 以同样方式被拒：有这些标志时根本没有可预览的 plan。
9. `--apply` 有东西要写而 `--record` 缺失。

拒绝 1–3 发生在只加载了 manifest 和 adapters 之后：还没读 `build/`、live 或 ledger。从 5 起，`--apply` 的 deploy 已经走过了设备 area 步骤，这也是该步骤在写用户环境之前要先问的原因。

跑到最后的 deploy 即使有目的地被跳过为 `asked` 也以 0 退出；它们列在汇总行里。给了 `--park-unmanaged` 则改为接管，同标志的 dry run 把每一个列为 `takeover`：deploy 被评审的 plan，就是将要运行的那组标志的 plan。

带 `--park-links` 时，`--apply` 的 deploy 先 park 每个挡在 live 根与目的地之间的链接，然后重新构建 plan，因为链接消失后它背后的目的地就不存在了。链接嵌套时，被 park 的是最靠近 live 根的那个：其余只能经由它到达，它一消失就不在任何目的地的路径上。dry run 什么都不 park，所以无法展示重建后的 plan；它把两半都展示出来。每个链接列为 `park-link`，它后面的每个目的地按重建后的 plan 将持有的 `deploy` 行显示，无论该目的地今天 plan 的是什么。不给标志时 dry run 像 `--apply` 一样被拒（拒绝 8）：一个什么都不列、以 0 退出的预览会被读成无事可做。`status` 给出这个案例的另一半：当这种链接背后的内容已经等于 build 时，它的行是 `noop`，会以同样方式被误读；所以 status 保持 plan 原样，在 stderr 上点名链接，以 1 退出。

## 3. 渲染模型

canonical 内容只写一次，用仓库自己的方言。`document.py` 把文件解析为 frontmatter、章节、围栏代码和节点；`shell.py` 把它变成一个 agent 的字节。

| canonical 里写的 | 每个 agent 变成 | 何时失败 |
|---|---|---|
| `/user:<id>` | 该 agent 的表面形式，来自 `commands.syntax` 和 `ref_sep` | id 不指向任何命令——build 被拒（§4） |
| `{{ref:<canonical-path>}}` | 该资产在 agent 自己 home 下的路径；对内联进扁平 entry 的 Tier-1 模块，是其章节名 | 该 agent 的 build 不产出目标——`ShellError` |
| `{{env:NAME}}` | 设备值，build 时烘焙；只有 `WORKSPACE` 和 `WORK_AREA_DEFAULT` 两个名字 | 其他任何名字——`ShellError` |
| `{{home}}` | adapter 的 `home_dir` | adapter 没有时 |
| `<!-- agent:NAME --> … <!-- /agent -->` | `NAME` 保留，其余 agent 移除 | 嵌套、未闭合、孤立或近似（near-miss）标记——`DocumentError` |

标记必须独占一行；围栏代码内不识别，围栏内的槽位照常投影。

一条命令由命名空间和文件名主干共同命名，规则的两侧都被检查。引用按原文判读：别的命名空间（`/admin:x`）、命名空间大小写不同（`/User:commit`），都不指向任何命令；`/user:` 后面跟着任何不干净 id 的东西同理——id 是小写字母、数字和连字符——无论是开头就不像（`/user:.hidden`），还是粘着大写词或 `_`（`/user:checkContext`、`/user:my_cmd`），或是 `.` 后带字母数字（`/user:commit.md`）。id 之后的标点是散文。投影只认小写命名空间加 id：`/User:commit` 和 `/user:.hidden` 原样落地，`/user:my_cmd` 只有 `/user:my` 被改写，所以它们在任何 agent 上都不是命令。`/user:<id>` 这样的 `<…>` 占位符是文档，原样保留。

命令文件按同一条规则判读。`canonical/commands/user/` 之外的——目录按拼写比较——仍会被 build：在 Claude Code、OpenCode 和 Codex CLI 上是 `commands/<stem>.md`，在 DeepSeek Harness 上是 skill，而 `/user:<stem>` 于是不全是它在每个 agent 上的名字：两者只在丢掉命名空间的 DeepSeek Harness 上相遇，别处都不相遇。文件名主干不是 id 的，无法在每个 agent 上回应一条引用；渲染器同样拒绝它，为了 DeepSeek Harness。扩展名拼成 `.MD` 的文件在 Windows 上是命令，在大小写敏感的文件系统上不可见。`build` 拒绝所有这些；`doctor` 在同一检查下报告它们。

每个文件按两种模式之一产出：

- **Rendered**——commands、agents 和 entry。shell 投影 frontmatter 和命令。frontmatter 策略是 `allow`（其余全丢）、`transform`（改键名并反转布尔）和 `add`（附加常量）。
- **Verbatim**——memory 模块、skills、support assets 和 scripts。书写的布局与 frontmatter 键序保留；槽位和 agent 块照常投影。非 markdown 文件和脚本只投影 `{{ref:}}`、`{{env:}}` 和 `{{home}}`。

agent 之间的差异无法用数据表达时，写成 agent 条件块，让它留在同一份文件里、挨着它所限定的规则。两条规则防止方言泄漏：memory 指针永远是 `{{ref:…}}` 槽位，绝不写部署后的路径；skills 和 support assets 不携带命令语法。

### 一套 canonical 方言，四种表面

canonical 内容只写一次，用这个仓库自己的方言。每个 adapter 声明如何把它投影到自己的 agent 上：

| | Claude Code | OpenCode | Codex CLI | DeepSeek Harness |
|---|---|---|---|---|
| 配置根 | `~/.claude` | `~/.config/opencode` | `~/.codex` | `~/.dsh` |
| Always-on 入口 | 内联 memory 模块的薄 `CLAUDE.md` | 扁平 `AGENTS.md` | 扁平 `AGENTS.md` | 扁平 `AGENTS.md` |
| canonical 的 `/user:<id>` 引用变成 | `/user:<id>` | `/user-<id>` | `/user-<id>` | `/<id>` |
| Commands 位于 | `commands/user/<id>.md` | `commands/user-<id>.md` | `commands/user-<id>.md` | `skills/<id>/SKILL.md` |
| 谁能发起命令 | 模型可以，除非命令是 user-only | 只有用户：命令是 TUI-only | 不是模型；runtime 是否加载 `commands/` 未验证 | 模型可以，除非命令是 user-only |
| Role agents | Markdown + overlay（`tools`、`model`） | Markdown + overlay（`mode`、`model`） | TOML | model-only skills（`role-<id>`） |

同一套机制投影 frontmatter 策略和 agent 条件块（`<!-- agent:NAME --> … <!-- /agent -->`）。agent 看不懂的键被丢弃；`model-invocable` 在 agent 有自己的开关时映射过去——Claude Code 和 DeepSeek Harness。OpenCode 和 Codex CLI 没有等价物，键被丢弃且无物替代。`{{home}}` 解析到各 agent 自己的配置根，所以共享规则从不硬编码某个 agent 的路径。

谁能发起命令，是同一句 canonical 话在不同 agent 上必须含义不同的地方。"At session start, read `SESSION-BOOTSTRAP.md`" 是模型在哪都能照做的指令，而"运行某条命令"的命令不是：它在 Claude Code 和 DeepSeek Harness 上可以被照做；在 OpenCode 上不行，那里命令是 TUI-only；在 Codex CLI 上也不行，那里 runtime 是否加载 `commands/` 本身未验证。为每个 agent 重写每一句这样的指令会让句子翻倍，所以 entry 用 agent 块对那两个 agent 各声明一次差异：指令命令模型运行的命令，从部署的文件照做；指令只提及的命令，留给用户，请用户运行。这个区分靠的是对指令文本的规则而不是标记，因为这两个 agent 会从部署文件里丢掉 `model-invocable`：文本只能命令模型去运行一条模型本来就能运行的命令。静态检查在它力所能及处守住这条规则——拒绝它识别得出的命令式——并有测试在两个 agent 识别得出的范围内、对仓库现状持守它，因为提到用户的句子（"If the user asks, run …"）不在检查范围内。今天 always-on 文本没有直接命令模型运行任何命令；它提及的 model-invocable 命令（`user:check-context`、`user:consult`）是被提及，不是被命令。

### 投影保不住什么

同一张表反着读。不能用数据表达的差异，被记录下来，而不是留给读者自己发现：

| Agent | 丢弃或改变了什么，为什么 |
|---|---|
| Claude Code | 无损失：canonical 就按这个形态书写。`model-invocable: false` 写成该 agent 自己的开关 `disable-model-invocation: true`。 |
| OpenCode | `allowed-tools` 和 `model-invocable` 被丢弃——agent 没有等价物；工具限制通过钉住 `agent` 表达，命令只能从 TUI 发起。`user:` 命名空间变成文件名前缀。角色的 canonical `tools` 和 `model` 被丢弃，由 overlay（`mode`、`model`）重新声明。 |
| Codex CLI | `allowed-tools` 和 `model-invocable` 被丢弃且无物替代，user-only 命令在这个 agent 上不带可调用性标记。角色的 `model` 和 `tools` 被丢弃，从父会话继承。`commands/` 和 `skills/` 在本 adapter 所用的位置没有文档。 |
| DeepSeek Harness | Commands 和 role cards 变成 skills，损失见 [DESIGN-PRINCIPLES.md](DESIGN-PRINCIPLES.zh-CN.md) §3.3。 |

来源是每个 `adapters/<agent>/adapter.yaml`：它的 `notes` 块和 frontmatter 策略。

2026-12-27 的一次 build 产出 189 个文件：Claude Code 49、OpenCode 47、Codex CLI 47、DeepSeek Harness 46。DeepSeek Harness 没有 `commands/` 或 `agents/` 目录：它的 14 条命令和 4 张角色卡都投影为 skills。

## 4. 对指令文本的静态检查

两项检查存在的理由与 `doctor` 的 guardrails 相同：错误会在每个 agent 上成功渲染，事后才误导。

| 检查 | 范围 | 报告 |
|---|---|---|
| `/user:<id>` 引用指向 `canonical/commands/user/<id>.md` 这条命令，且每份命令文件都在该路径下、以 id 为文件名主干 | `canonical/` 下每个 markdown 文件，及每份命令文件 | 引用给 `path:line: …`，附它不是命令的原因；命令文件给 `path: …`，附 `/user:<stem>` 不全是它的名字的原因 |
| 面向模型的文本不命令 user-only 命令 | entry、memory 模块、role agents 和 skills 的散文；围栏代码跳过 | `path:line: the model cannot run the user-only /user:<id> — ask the user to run it` |

第二项检查刻意收窄，因为误报会卡住 build。它命中的条件是：一个命令式动词（run、execute、invoke、call、use、start、enter、type、launch）配一条模型无权调用的命令，句子不提用户、不提询问或建议，动词前没有否定。否定标记的是禁令（"never run …"）；分号结束它的作用域，冒号不结束。列表项或表格行是独立的句子，所以提到一次用户不能豁免其下方的命令式，以冒号收尾的引导语（"Do not:"）管辖其后的列表。命令正文不在范围内：它们混有面向模型的步骤和面向用户的文本，同样的措辞在那里是正确的。

收窄在另一个方向有代价："It cannot be skipped: run …" 和 "Not only run …" 会通过。盲区列在 `lint.py` 的 docstring 里。

它也不检查提到用户的句子（"If the user asks, run …"），所以单靠它并不能让每条被命令的命令都变成模型可运行的——这正是 entry 里 OpenCode 和 Codex CLI 的 agent 块所依赖的性质。`tests/test_lint.py` 里的一个测试对仓库现状持守它：user-only 命令只在交接时被命令。两者都只按一种形式读命令式——上表动词之一指向命令；"commit via `/user:x`" 两边都看不见。

`build` 在渲染前跑两项，失败即拒绝。`doctor` 以 `file:line` 报告同样的发现。build 跑不了时——被拒或崩溃——它的资产引用检查以 `not checked — …` 细节失败，因为没有树可查。

格式错误的 agent 标记不归这些检查管，但结局相同：build 打印 `build refused:` 附文件与行，exit 2，什么都不写。

## 5. 部署安全

**指纹。** `build/` 是生成且未被追踪的，git 说不出它是否过期。`build/.fingerprint.json` 因此记录 build 的两端。它读了什么：`manifest.yaml`、`canonical/`、`adapters/`、`vars.yaml`、`state/vars.local.yaml` 和解析后的设备值的哈希，以及构建了哪些 agent。它写了什么：`build/<agent>/` 下每个文件的哈希，从磁盘读回。当输入现在的哈希不同、被请求的 agent 不在那次 build 里、或某个已构建 agent 的树不再是 build 写下的样子——文件被编辑、文件消失、或出现了没有任何东西产出的文件——`deploy` 拒绝。最后一项检查重要，因为 `deploy` 复制 adapter 条目下的所有东西，而输入相等只证明没人改过源。`build/<agent>/` 下的链接以同样方式让树过期，在它自己的路径上点名：build 写文件、从不写链接，那里有一个就是事后放进去的，检查不会跟着它看通向哪里。`build/` 本身优先：当它是链接时，其他一切都会穿过它读，所以无论链接通向哪里，树都算过期。这样的消息把链接列在其他变更之前，建议是移除链接重新 build。已构建 agent 树下读不了的目录同样让树过期——它下面的东西没被看到——无法列出的 `build/` 也一样，免得 `doctor` 把 `build`、`deploy` 和 `status` 都拒绝的东西叫新鲜。读不了的指纹按不可读报告，不抛异常。`doctor` 以"build is fresh"报告同一裁决。设备值被哈希的是值本身，不是其来源：解析出相同值的两个 shell 产出相同的树，为别的设备烘焙的树被拒绝。
指纹是一致性记录，不是签名——它就在 `build/` 里——`--force` 是显式越过它的方式。

**决策。** `planner.py` 是唯一决定如何处置目的地的模块。四个 adapter 都部署副本，所以在用的表是：

| 目的地的状态 | 动作 |
|---|---|
| 不存在 | `deploy` |
| 存在，ledger 无记录 | `ask` |
| 受管目录里持有 harness 未部署的条目 | `ask` |
| 被链接替换的受管副本 | `park-deploy` |
| live 内容与 build 不同 | `park-deploy` |
| ledger 记录的哈希与 build 不同 | `park-deploy` |
| 其他一切 | `noop` |

第三行在所有目标都是文件时休眠，今天正是如此。

`ask` 是 harness 没放的东西受保护的方式。它被跳过并报告；deploy 继续其余。`--park-unmanaged` 改为接管这样的文件：原件先 park，副本再落位。dry run 只在给了标志时才展示接管。

**写入。** `executor.py` 是唯一写 live 的模块，守五条规则：

- `ask`、`noop` 和 `commit` 绝不碰文件系统。
- 不删除任何东西。目的地上原有的东西移到 `state/parked/<timestamp>/<镜像目的地路径>/`，两个同名文件不会互相覆盖备份。
- 副本先写到目的地旁边的唯一临时文件，再原子移入；写到一半崩溃，旧文件完好。结果读回并按 SHA-256 比较。
- 链接按链接本身 park：移动的是 junction 或 symlink，它指向的东西既不复制也不删除。跨卷时普通 move 被拒，junction 在新位置重建而不是按它引领的目录复制——除非其目标是网络路径，那种无法重建：move 被拒，链接留在原地。被 park 的链接仍通向其目标：park 只把它移出目的地的路径，仅此而已。
- 同一动作应用两次收敛：第二轮 plan 出 `noop`。

**Ledger。** `state/deploy-manifest.json`（设备本地，gitignored）为每个目的地记录部署了什么及其哈希。`deploy --apply` 不带 `--record` 被拒绝，因为未记录的部署会让下一轮对刚写的文件报 `ask`。ledger 在结束时保存，即使后面的文件失败了。未知的 ledger schema 是硬错误，绝不静默重写。

**孤儿。** 副本部署从不删除，改名或移除的文件会永远留在 live。`diff` 报告三种状态——`missing`、`differs` 和 `orphan`（live 在受管目录内有它，build 没有）——`deploy --park-orphans` park 孤儿，adapter 在 `ignore_orphans` 里列的前缀除外。受管目录内的链接是一个条目，在它自己的路径上，它指向的东西永不被列出。build 在它下面没有任何东西时它是孤儿，park 它移动的是链接本身。build 在它下面有文件时，那些文件穿过链接读取比较，链接改报 `differs`：归 `--park-links` park，然后重建 plan（§2）。build 树里的链接不与任何东西比较、报 `differs`，live 在它下面持有的东西不做评判；那里读不了的目录同样报告。扫描曾经会走进目录 junction 并列出背后的文件；在曾经以 junction 部署的设备上，那些是本仓库自己的源。

**`doctor`** 在部署前跑 12 项检查：PyYAML 在；manifest 和 adapters 加载；memory 指针是仓库路径；非渲染区不带命令语法；没有命令遮蔽内置命令；skill 引用有声明；设备值使用 `{{env:…}}` 槽位；设备 area 已注册；§4 的两项静态检查；资产引用不出 agent 自己的 build；build 新鲜。因软依赖缺失而跑不了的检查既不是通过也不是失败：没有 workspace 注册表时，`device area is registered` 打印 `SKIP` 附原因，因为什么都没检查，exit code 保持 0。因 build 被拒而跑不了的检查是失败（§4）。

**部署安全实战。** 向一个只含一个用户自有文件的全新 OpenCode 配置目录做首次部署：

```text
$ harness deploy --agent opencode --dry-run --no-env
would change: 73 | asked: 1 | total: 74

$ harness deploy --agent opencode --apply --no-env
refusing to apply 73 change(s) without --record: the ledger would desync ...

$ harness deploy --agent opencode --dry-run --park-unmanaged --no-env
would change: 74 | asked: 0 | total: 74

$ harness deploy --agent opencode --apply --park-unmanaged --record --no-env
changes: 74 | parked: 1 | asked: 0 | total: 74

$ harness status --agent opencode
summary: {'noop': 74}
```

*（输出来自 2026-11-30 记录的那次 deploy；数字是那一轮的，不是今天这棵树）*

那个 `asked` 的目的地是原本就在的文件。在 deploy 被告知接管之前它不会被碰——带该标志的 plan 把它列为 `takeover`——接管后其原内容保存在 `state/parked/` 下。

## 6. 保证与钉住它们的测试

上面的每条保证都被契约测试钉住；套件是 19 个模块、408 个测试——本机 407 通过、1 个跳过（它需要设备本地的 deploy manifest）。

| 保证 | 钉住它的测试 |
|---|---|
| 文档模型与标记规则 | `test_document.py` |
| agent 方言来自 adapter 数据 | `test_shell.py` |
| 角色卡：overlay 注入、不重新包裹 | `test_agent_render.py` |
| build 树完整：一个相对路径，两个根 | `test_build_tree.py` |
| 指令文本静态检查；build 对其拒绝；always-on 文本不命令 user-only 命令 | `test_lint.py` |
| 部署门：`--record`；`--dry-run` 与 `--apply` 互斥 | `test_render.py` |
| 新鲜度指纹覆盖输入与写出的文件；`--out` 按解析位置判断 | `test_fingerprint.py` |
| 链接是叶子：不经链接列任何东西；`build`、`deploy` 和 `status` 拒绝持有链接的树，build 什么都不写 | `test_inspector.py`、`test_fingerprint.py`、`test_diff.py`、`test_cli.py` |
| 决策表 | `test_planner.py` |
| 观察只读且 junction 感知 | `test_inspector.py` |
| executor 是唯一写者；park 不删除；链接按链接本身 park；幂等 | `test_executor.py` |
| Ledger schema 2 | `test_ledger.py` |
| build ↔ live 比较，含孤儿 | `test_diff.py` |
| Doctor guardrails | `test_doctor.py` |
| 设备 area 环境步骤 | `test_device_env.py` |
| Build → targets → deploy，端到端 | `test_cli.py` |
| 部署的 OpenCode always-on prompt | `test_harness_prompt.py` |
| DeepSeek Harness 投影 | `test_dsh_adapter.py` |

三个模块在引擎之外，钉的是内容：`test_commit_lane.py`（提交评审分类器）、`test_deepseek_search_mcp.py`（搜索 MCP server，离线），以及 `test_harness_prompt.py` 中每次运行都从源重新推导 `build/opencode/AGENTS.md` 的部分。

套件需要两样全新 checkout 没有的东西。新鲜的 build：测试与 `build/` 比较，所以 `canonical/` 或 `adapters/` 变过之后，`pytest` 前先跑 `harness build`。以及 `state/vars.local.yaml` 里的 `paths.work_area_default`：`tests/conftest.py` 对每个测试都从环境清除 `WORKSPACE`、`WORK_AREA_DEFAULT` 和 `WORK_AREA`，export 的值永远到不了测试。`.github/workflows/ci.yml` 声明占位设备值，然后在 Ubuntu 和 Windows 上以 Python 3.12 跑 `build`、`doctor` 和套件。

## 7. 内容地图

以 2026-12-27 列出 `canonical/` 下每个 `{{ref:…}}` 槽位计：104 个槽位，分布在 29 个文件，指向 27 个不同目标，每个都存在。槽位是 build 验证的唯一的边；无槽位的点名不计，build 也不检查它。

槽位按书写位置分：commands 31、Tier-2 模块 36、Tier-1 模块 18、skills 12、templates 2、一个 support asset、entry 4。always-on 层——entry 和 Tier-1——持有其中 22 个，分布在 12 个文件中的 9 个：`identity`、`security` 和 `web-search` 不指向任何东西，只被指向。

被引用最多的文件——改这些时把范围看全：

| 文件 | 被多少文件引用 | 主要来自 |
|---|---|---|
| `memory/subagents.md` | 10 | commands、Tier-1、Tier-2、一个 skill、一个模板、entry |
| `memory/refusal-protocol.md` | 9 | Tier-2、commands、Tier-1、一个 skill、entry |
| `memory/planning-artifacts.md` | 5 | commands |
| `memory/identity.md` | 4 | support assets、commands、Tier-1 |
| `memory/session-protocol.md` | 6 | commands、Tier-2、一个 skill、Tier-1 |
| `memory/quality-assurance.md` | 5 | Tier-2 |
| `memory/error-recovery.md` | 4 | Tier-2、一个 skill、Tier-1 |
| `memory/review-ceremony.md` | 4 | commands、Tier-1、Tier-2 |

没有无引用的 memory 模块。`memory/subagents.md` 被指的槽位最多（17）。

## 8. Workspace 接口

一些 commands 和 skills 读写一个伴生数据仓库——*workspace*——它不发布。harness 把它当软依赖：

- 引擎只在两处读 `<WORKSPACE>/areas.toml`——`doctor`，检查烘焙的 `WORK_AREA_DEFAULT` 是注册过的 area；以及下面的 deploy 步骤，取候选列表。注册表缺失报告为 `SKIP`——检查没跑，所以不担保任何东西——绝不作为失败。
- `manifest.yaml` 的 `soft_dependencies` 是文档：没有引擎代码读它。
- 接口本身——一个脚本、一份注册表、固定顺序的四个路由轴——在 `/log` skill（`canonical/skills/log/SKILL.md`，"Log Location"）里说一次。其他模块指向那里。

**一个值，两个名字。** build 时，`{{env:WORK_AREA_DEFAULT}}` 在进程环境里也回应更旧的 `WORK_AREA`，因为改名前写的 live Claude settings 仍在 export 它。别名只为 build 存在：workspace 的解析器只读 `WORK_AREA_DEFAULT`。

**设备 area 步骤。** `{{env:WORK_AREA_DEFAULT}}` 优先进程环境，workspace 的解析器不读别的。只存在于 `state/vars.local.yaml` 的值因此会烘焙进 build，却永远到不了解析器。所以 `deploy` 有一步写到 agent 目录之外：`device_env.py` 把这台设备声明的 area 与用户环境持有的比较，有人在场时写入前先问——Windows 上写 `HKCU\Environment`，其他平台写 `~/.profile` 的一行 `export`。它不发明任何东西：未知 area 是错误，不同的既有值需要显式选择。变更只到达新会话。这一步刻意跑在新鲜度门之前：新设备可能还没有可用的 build，而这不该挡住唯一能让路由生效的步骤。`--no-env` 跳过它。

## 9. 预算与已验证范围

**Always-on 体量。** Claude Code 加载薄 `CLAUDE.md`（5,644 字节），import 11 个 Tier-1 模块（24,378 字节）。另外三个 agent 加载一个 Tier-1 内联的扁平文件：OpenCode 28,855 字节、Codex CLI 28,493 字节、DeepSeek Harness 28,233 字节。按需加载的 Tier-2 模块共 34,829 字节。

**各 agent 记录的上限：**

| Agent | 记录的上限 | 来源 |
|---|---|---|
| DeepSeek Harness | 每条指令链 65,536 字节；compaction 压力触发时，超过 8,192 字符的工具结果被裁剪 | `adapters/dsh/adapter.yaml` |
| Codex CLI | Codex "stops adding files once the combined size reaches the limit defined by `project_doc_max_bytes`"——默认 32 KiB | Codex 文档 `guides/agents-md`，2026-12-26 阅读，记录于 `adapters/codex/adapter.yaml`；未实测 |

该页没说全局文件是否计入合并大小。如果计入，约 28.2 KB 的扁平文件给项目自己的指令文件留下约 4 KB——Tier-1 增长时要盯住的 trade-off，不是已验证的失败。

**已验证范围。** 测试对四个 agent 都跑 build。live 面没有验证到同样深度，仓库记录了它停在哪里。本表缺失的条目并不因此算已验证：

**本版本在 live agent 上记录为已验证的内容。**

| Agent | 记录的 live 验证 |
|---|---|
| Claude Code | 经 `commands/user/` 子目录的 `/user:<id>` 调用（`check-context`、`consult`、`recover`；2026-11-02） |
| OpenCode | 部署的 always-on prompt，2026-11-03 审计（`tests/fixtures/opencode-harness-audit.md`），且 `tests/test_harness_prompt.py` 每次运行都从源重新推导 |
| DeepSeek Harness | 版本 0.2.2-rc.5 的部署树与 ledger；仍未验证的——`/name` 参数处理、subagent 加载角色卡——列在 `plans/dsh-adapter.md` |
| Codex CLI | 无 live 验证记录。`AGENTS.md` 和 `agents/*.toml` 位于文档所指位置；`commands/` 和 `skills/` 在本 adapter 所用位置无文档。见 `adapters/codex/adapter.yaml` 的说明 |

其余记录是每个 `adapter.yaml` 的 `notes`，以及 DeepSeek Harness 的 `plans/dsh-adapter.md`。

## 10. 未实现的部分，与记录为开放的事项

**本引擎未实现：**

- **Settings 轴。** `bin/harness` 只部署内容。`adapters/` 里的 settings 模板记录了预期的设备轴；基于变体的 `settings` 块被跳过，而不是半部署。Codex CLI 和 DeepSeek Harness 未声明任何 settings。
- **链接部署。** planner 仍保留 `relink` 和 `commit` 裁决，但没有 adapter 使用 link 模式。

**已知边界，明说而不是藏起来：**

- 指纹不覆盖引擎自己的代码。改了 `bin/harness/` 之后，自己跑 `harness build`。
- 链接在引擎枚举树的地方被判，不是处处（§2）。坐在链接后面的 build 输入穿过链接读取；本身就是链接的 live 根穿过链接写入。
- subagent 从父级继承什么，四个 agent 都没有记录。harness 显式传递上下文，把 fresh context 当作需要确立的条件，不是它能声称的属性（`canonical/principles/memory/subagents.md`，"Context Passing to Subagents"）。
- 只有内容失败才算拒绝。其他任何 build 错误——源文件缺失、YAML 格式错——都是未捕获异常：traceback 加 exit 1。
- `--json` 只对 `status` 打印 JSON；`doctor` 和 `diff` 接受该标志但忽略。
- `--axis all` 行同 `--axis content`。

**记录为开放，在发现处记录：**

- Codex CLI：命令与 skill 投影指向现有文档未列出的目录（`adapters/codex/adapter.yaml`）。
- DeepSeek Harness：`/name` 参数处理与 subagent runtime 未验证；文档是独立事项（`plans/dsh-adapter.md`，status 行）。
- Web-search 规则：开放草稿，含未核对的后续动作（`docs/specs/websearch-rules.md`）。
- `docs/module-knowledge.md` 尚不存在（`AGENTS.md`）。
- 行为评估：harness 是否改变模型的行为，靠静态检查和走场景检验，没有记录在案的真实模型运行。`plans/advisory-collaboration.md` 保有八个起步场景。
- `status` 在 agent 没有 build 树时以 0 和空 plan 退出，而同样情况 `deploy` 拒绝（§2，拒绝 7）。

`DESIGN.md` §7 是已退役引擎的 phase plan，不是路线图。

## 11. 文档：现行与历史

每份文档在自己的 header 里说明它是什么：现行的不需要标签，其余每一份都带着标注 2026-12-26 的状态说明。

| 状态 | 文档 |
|---|---|
| **现行** | `ARCHITECTURE.md`、`DESIGN-PRINCIPLES.md`（中文版 `DESIGN-PRINCIPLES.zh-CN.md`）、`README.md`（中文版 `README.zh-CN.md`）、`AGENTS.md`、`manifest.yaml`、`vars.yaml`、`adapters/*/adapter.yaml`、`docs/env-variables.md` |
| **现行，内含记录** | `plans/dsh-adapter.md`（已部署；列出未验证项）、`plans/advisory-collaboration.md`（已完成；DESIGN-PRINCIPLES.md §3.2 背后的设计记录） |
| **设计伴读，带日期记录** | `docs/specs/harness-class-model.md`——`bin/harness/` 所依据的模型，截至 2026-11-02；后半是当天的实现日志 |
| **开放草稿** | `docs/specs/websearch-rules.md` |
| **带日期的笔记** | `docs/tips/`（设备本地的修复与上游缺口，与部署层无关）、`tests/fixtures/opencode-harness-audit.md`（2026-11-03 快照） |
| **历史——设计（Evolution）** | `DESIGN.md`（顶部有当时/现在对照表）、`docs/dependency-map.md` |
| **历史——spec 与记录** | `docs/specs/harness-scope-split.md`（本引擎从中长出的 spec）、`docs/specs/skill-command-triage.md`、`docs/handoff-2026-10-27.md`、`docs/opencode-spike-2026-10-27.md` |

历史文档按原文保留。其中陈述只关于它标注日期那天的系统；它与本文不一致时，本文说的是现在，历史文档是为什么的记录。
