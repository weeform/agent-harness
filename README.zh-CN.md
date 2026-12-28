# agent-harness

[![CI](https://github.com/weeform/agent-harness/actions/workflows/ci.yml/badge.svg)](https://github.com/weeform/agent-harness/actions/workflows/ci.yml)

[English](README.md) | 中文版

**一个跨 agent 的框架：context engineering、行为治理与工作流编排。**

这是一套个人日常使用、仍在演进中的 agent harness，作为一个完整的工作实例发布：分层指令、上下文管理、工作流约束、跨 agent 适配与自动化验证，如何把一个 coding agent 纳入可治理的工程过程。

每个 coding agent 都把配置放在自己的目录、自己的格式里；为多个 agent 手工维护同一套规则有三种失败方式：副本漂移、设备值泄漏、无从验证。本仓库为 rules、skills、commands 和 role agents 保留**单一事实来源**——在 `canonical/` 只写一次，在 `adapters/` 按 agent 适配，由 `bin/harness` 渲染、检查和部署——并为四个 agent 渲染：**Claude Code、OpenCode、Codex CLI 和 DeepSeek Harness**。

- **设计思想** —— [DESIGN-PRINCIPLES.md](DESIGN-PRINCIPLES.md)（中文版 [DESIGN-PRINCIPLES.zh-CN.md](DESIGN-PRINCIPLES.zh-CN.md)）：六条设计原则、harness 如何工作、三个完整案例。
- **系统现状** —— [ARCHITECTURE.md](ARCHITECTURE.md)（中文版 [ARCHITECTURE.zh-CN.md](ARCHITECTURE.zh-CN.md)）：对照 `bin/harness/` 代码核实的参考。
- **设计历史** —— [DESIGN.md](DESIGN.md)：第一代引擎的历史设计记录。

## 架构一览

三大支柱与承载它们的引擎：

```text
                      人的意图
                            │
                     行为治理
         授权 · Review gate · 证据
                            │
                    上下文工程
          Always-on · On-demand · Task context
                            │
                    工作流编排
           Plan · Delegate · Review · Hand off
                            │
                   配置引擎
             Parse · Check · Render · Deploy
                            │
         ┌─────────────┬────┴────────┬────────────────┐
         ▼             ▼             ▼                ▼
    Claude Code    OpenCode      Codex CLI     DeepSeek Harness
```

中间三层是支柱，阅读顺序任意；每层只在 `canonical/` 写一次，由引擎投影到四个 agent。

## 仓库里有什么

| 回答的问题 | 落在哪里 |
|---|---|
| **Context engineering** —— agent 被告知什么、什么时候被告知、什么要等到需要时才给 | `manifest.yaml` 加载顺序、`canonical/principles/entry.md`、Tier-1 / Tier-2 memory 分层、skills（[DESIGN-PRINCIPLES](DESIGN-PRINCIPLES.zh-CN.md) §1.1、§2.1） |
| **Behavioral governance** —— agent 可以独自决定什么、什么必须先问、什么绝对不能做 | Always-on memory 模块：确认门、协作契约、review 分道、声明的置信度（[DESIGN-PRINCIPLES](DESIGN-PRINCIPLES.zh-CN.md) §1.2–1.4、§2.2） |
| **Workflow orchestration** —— 一个任务、一次委派和跨会话存续的状态如何流转 | `workflow-discipline.md`、`subagents.md`、`session-protocol.md`、`canonical/agents/`、`/log` 与 `/todo` skills（[DESIGN-PRINCIPLES](DESIGN-PRINCIPLES.zh-CN.md) §2.2–2.4） |
| **工程实现** —— 一份内容如何可验证地到达格式各异的四个 agent | `adapters/`、`bin/harness`、`tests/`（[ARCHITECTURE.md](ARCHITECTURE.zh-CN.md)） |

部署的是什么：

| 内容 | 数量 | 说明 |
|---|---|---|
| Memory 模块 | 17 | 11 个 always-on（Tier-1，加载顺序在 `manifest.yaml` 声明），6 个按需加载（Tier-2） |
| Skills | 5 | 任务需要时模型加载的协议与知识类 skill |
| Commands | 14 | 用户发起的工作流，如 `/user:commit`、`/user:handoff`、`/user:consult` |
| Role agents | 4 | `architect`、`engineer`、`pm`、`researcher` |
| Support assets | | 模板（spec、plan、reviewer spawn）、scripts |

2026-12-27 的一次 build 为四个 agent 产出 189 个文件。

## 快速开始

要求：Python 3.11+（CI 用 3.12 跑）、PyYAML 和 pytest。下文的 `harness` 代表 `python bin/harness/cli.py`。

```bash
git clone https://github.com/weeform/agent-harness.git
cd agent-harness
python -m pip install pyyaml pytest

# 1. 首次 build 前填好模板——build 会把它们烘焙进去，而 build 和 doctor 不检查它们：
#      canonical/principles/memory/identity.md
#      canonical/principles/memory/user-profile.md
#      canonical/commands/user/company-git.md
#    vars.yaml 的 identity 块留着同样的值作参考；引擎不读它。

# 2. 设备值：两个在新机器上都没有可用默认。都要声明；该文件被 gitignore。
mkdir -p state
cat > state/vars.local.yaml <<'EOF'
paths:
  workspace: ~/github/workspace     # 你的任意目录（作者的布局；见下文"范围与状态"）
  work_area_default: personal
EOF

# 3. Build、检查、测试——改了上面任何内容之后重新 build
harness build       # canonical + adapters -> build/<agent>/
harness doctor      # 12 项预检；SKIP 标记没能跑的一项
python -m pytest tests    # 需要 build 和上面的文件；见"测试需要什么"

# 4. 部署：先预览，再用相同选项应用
harness deploy --agent opencode --dry-run --no-env     # 展示 plan；不改任何东西
harness deploy --agent opencode --apply --record --no-env    # plan 是什么就落什么
harness status --agent opencode
```

`build`、`doctor`、`deploy` 和测试要在同一个 shell 里跑。设备值先从环境解析，再从 `vars.yaml` + `state/vars.local.yaml` 解析，build 必须与生效值一致。`--no-env` 跳过设备 area 的环境步骤，该步骤服务于 [DESIGN-PRINCIPLES.md](DESIGN-PRINCIPLES.zh-CN.md) §1.5 与下文"范围与状态"描述的伴生 workspace。

存在但从未被 harness 部署过的目标会被保留并报告为 `asked`；`--park-unmanaged` 接管它（dry run 也要传），`--park-links` 先 park 挡在目的地路径上的链接。[ARCHITECTURE.md](ARCHITECTURE.zh-CN.md) §5 走了一遍第一种情况并给出规则。

**测试需要什么。** 全新 checkout 两者皆无，这就是上面先 build 的原因：

- `state/vars.local.yaml` 里的 `paths.work_area_default`（上面写的那个文件）。测试套件对每个测试都从环境清除 `WORKSPACE`、`WORK_AREA_DEFAULT` 和 `WORK_AREA`，所以 export 过的值不够：没有这一条，从仓库自身设备值渲染的那些测试会以 `unknown environment slot 'WORK_AREA_DEFAULT'` 停下——全新副本 build 后是 408 个中的 10 个。
- 一份新鲜的 build。测试把渲染结果与 `build/` 比较，所以 `harness build` 在 `pytest` 之前。

## 范围与状态

- **这是私有仓库的公开版**，历史从此开始。`records/`（决策、评审、部署与迁移记录）和 `archive/`（退役内容）不发布。`AGENTS.md`、`DESIGN.md` 和本文件各有一句说明；引用它们的文档保持原样。
- **个人部分是模板。** `identity` 和 `user-profile` 模块、`/user:company-git` 命令、`vars.yaml` 的 `identity` 块，都以 `<...>` 模板形式发布，不是任何人的真实配置。
- **伴生 workspace，有意保留。** 一些 commands 和 skills——workspace 管理、todo 和 log 路由——读写一个伴生数据仓库，后者有自己的 `scripts/area.py` 和 `areas.toml`（[DESIGN-PRINCIPLES.md](DESIGN-PRINCIPLES.zh-CN.md) §1.5、§2.4）。它不发布，也不在这里重新实现：这条边界是设计的一部分。本仓库只持有指令，并只记录一个指针（`vars.yaml` 的 `paths.workspace`、`manifest.yaml` 的 `soft_dependencies`）；数据归 workspace。引擎把它当软依赖——`doctor` 对缺失的注册表打印 `SKIP` 而不是失败——但这些工作流需要它（[ARCHITECTURE.md](ARCHITECTURE.zh-CN.md) §8）。
- **只有内容轴。** CLI 部署指令、commands、agents、skills 和 support assets。`adapters/` 里的 settings 模板记录了预期的 settings 轴，但 `bin/harness` 尚未部署它们；Codex CLI 和 DeepSeek Harness 完全没有声明 settings（[ARCHITECTURE.md](ARCHITECTURE.zh-CN.md) §10）。
- **路线图。** 不单独发布。`DESIGN.md` §7 是已退役引擎的 phase plan。本版本记录为开放的事项列在 [ARCHITECTURE.md](ARCHITECTURE.zh-CN.md) §10。
- **一个人的配置按原样保留为实例。** 内容按实际使用的样子发布，不做泛化。Identity 值是 `<...>` 模板；其余带着作者的工作条件，读者应当预期修改其中一些。时间戳是北京时间（`area.py now`，因为 agent shell 以 `TZ=UTC` 运行）。对话是中文、代码是英文（`identity.md`，"Language Preference"）。若干文件为 Windows shell 而写：六个提到 PowerShell，两个用了 `cygpath`。`vars.yaml` 把 workspace 路径默认成作者的。上文快速开始列出了首次 build 前要填的模板。
- **验证。** 每次 push 到 `main` 和每个 pull request 都跑三条命令：[.github/workflows/ci.yml](.github/workflows/ci.yml) 在 Ubuntu 和 Windows 上运行 `harness build`、`harness doctor` 和 `pytest`，checkout 里只有仓库本身和占位设备值。测试套件是 19 个模块、408 个测试；哪个测试钉住哪条保证，表在 [ARCHITECTURE.md](ARCHITECTURE.zh-CN.md) §6。本版本在 live agent 上记录为已验证的内容——以及未验证的——在 [ARCHITECTURE.md](ARCHITECTURE.zh-CN.md) §9。

## 浏览仓库

理解设计不需要部署任何东西。从问题出发：

| 想理解 | 从这里开始 | 完整走一遍在 |
|---|---|---|
| agent 的行为如何被约束 | `canonical/principles/entry.md` | [DESIGN-PRINCIPLES](DESIGN-PRINCIPLES.zh-CN.md) §1、§2.1 |
| Context engineering | `manifest.yaml` | [DESIGN-PRINCIPLES](DESIGN-PRINCIPLES.zh-CN.md) §1.1、§2.1 |
| 用户与 agent 的协作设计 | `plans/advisory-collaboration.md` | [DESIGN-PRINCIPLES](DESIGN-PRINCIPLES.zh-CN.md) §1.4、§3.2 |
| Review gate | `canonical/scripts/commit-lane.py` | [DESIGN-PRINCIPLES](DESIGN-PRINCIPLES.zh-CN.md) §1.2、§1.3、§3.1 |
| 多 agent 编排 | `canonical/principles/memory/subagents.md` | [DESIGN-PRINCIPLES](DESIGN-PRINCIPLES.zh-CN.md) §2.3 |
| 适配 agent 的能力差异 | `plans/dsh-adapter.md` | [DESIGN-PRINCIPLES](DESIGN-PRINCIPLES.zh-CN.md) §1.6、§3.3 |
| 配置如何被编译 | `bin/harness/renderer.py` | [ARCHITECTURE.md](ARCHITECTURE.zh-CN.md) §2、§3 |
| 一次 deploy 如何被决定 | `bin/harness/planner.py` | [ARCHITECTURE.md](ARCHITECTURE.zh-CN.md) §5 |

## 目录结构

```text
canonical/            单一事实来源，agent 无关
  principles/           entry.md + memory/（17 个模块）
  skills/  commands/  agents/
  templates/  scripts/
adapters/             每个 agent 一个目录：adapter.yaml、模板、overlays
bin/harness/          引擎
tests/                19 个测试模块
docs/  plans/         specs、笔记与 plan——现行版在用，其余在文件头标注了状态
DESIGN-PRINCIPLES.md  设计原则、harness 如何工作、案例
ARCHITECTURE.md       系统现状
DESIGN.md             第一代引擎的历史设计记录
manifest.yaml         内容清单、agent 注册表、always-on 加载顺序
vars.yaml             共享的非秘密变量
.agents/  .claude/  .github/
                      仓库自身的 harness：配置"在本仓库上工作"的 agent 会话——永不部署
```

| 文档 | 是什么 |
|---|---|
| [README.md](README.md) | 本概览与快速开始 |
| [DESIGN-PRINCIPLES.md](DESIGN-PRINCIPLES.md) | 设计思想：原则、如何工作、案例（[中文版](DESIGN-PRINCIPLES.zh-CN.md)） |
| [ARCHITECTURE.md](ARCHITECTURE.md) | 系统现状，对照代码核实（[中文版](ARCHITECTURE.zh-CN.md)） |
| [DESIGN.md](DESIGN.md) | 第一代引擎的历史设计记录，顶部有当时/现在对照表（[English](DESIGN.en.md)） |
| [plans/advisory-collaboration.md](plans/advisory-collaboration.md) | 顾问式协作规则背后的 plan 与设计记录 |
| [plans/dsh-adapter.md](plans/dsh-adapter.md) | DeepSeek Harness 适配 plan；列出仍未验证的内容 |
| [AGENTS.md](AGENTS.md) | 仓库自身的 harness——永不部署 |
| `docs/` | specs、笔记与带日期的记录；状态列在 [ARCHITECTURE.md](ARCHITECTURE.zh-CN.md) §11 |

## License

[MIT](LICENSE)

如果这份代码对你有所启发，欢迎点一个 star。
