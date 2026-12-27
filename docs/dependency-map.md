# claude-config 文件依赖关系图

> **Status: historical (Evolution), marked 2026-12-26.** Dependency map of the first layout
> (claude-config era: 3 Tier-2 modules, 16 commands, content deployed by link), generated
> 2026-10-23 and kept as written. It is not re-derived for the current tree. The content map as it
> is today is the "Content map" section of [ARCHITECTURE.md](../ARCHITECTURE.md).


> **Engine note (2026-11-03).** The content pipeline now lives in `bin/harness/` —
> `build` (canonical → build/), `diff` (build ↔ live), `deploy` (copy to live), `doctor`
> (content guardrails + build freshness). Four repo-harness skills drive it:
> `build-harness`, `review-harness`, `deploy-harness`, `sync-harness`.
> `bin/cfg.py` is retired and lives in the private archive, not in this publication; it is kept only for the
> settings-axis logic that was deliberately left out of the migration (D6). Every
> `cfg render|migrate|status` reference below is history, not the current CLI.

> 生成：2026-10-23 · 方法：全仓 grep 交叉引用提取 + 逐条人工核实（排除示例文本）
> 2026-10-27 注：本图仍为 claude-config 时代布局（路径 `memory/` 等），reposition 待办；`session-trace`、`claude-health-check`、`help-commands` 已退役（归档不随公开版发布）。
> 用途：理解配置整体结构，作为分层 review 的路线图
> 维护：结构性变更（新增/移动 Tier-1、Tier-2 文件或 agent）后更新此图

## 0. 如何读这张图

两类边：

| 边类型 | 含义 | 触发方式 |
|--------|------|---------|
| **加载依赖**（实线） | A 在运行时把 B 载入上下文 | `@import` / Skill 加载 / agent spawn / `/user:*` 调用 |
| **文字引用**（虚线） | A 正文提到 B，需要时人工 Read | "see `memory/xxx.md`" |

关键约束：**虚线引用不保证到达**。子代理和未加载的 skill 看不到虚线另一端的文件内容——这正是 spawn prompt 必须自包含的原因（见 `memory/session-protocol.md` spawn rules）。

## 1. 总体分层图

```mermaid
flowchart TD
    subgraph L0["L0 入口（会话开始加载）"]
        CLAUDE["CLAUDE.md<br/>优先级链 + @import"]
    end

    subgraph L1["L1 Tier-1 常驻 memory（11 个，@import，始终在上下文）"]
        identity["identity ⭐ 扇入王"]
        userprofile["user-profile"]
        security["security"]
        refusal["refusal-protocol"]
        qa["quality-assurance"]
        errh["error-handling"]
        gitc["git-conventions"]
        projc["project-conventions"]
        session["session-protocol"]
        kbound["knowledge-boundary"]
        websearch["web-search"]
    end

    subgraph L2["L2 Tier-2 按需 memory（3 个，经 Skill 加载）"]
        subagents["subagents<br/>语义/加载枢纽"]
        wfd["workflow-discipline"]
        invp["investigation-protocol"]
    end

    subgraph L3["L3 Skill 加载器 + 运维 skill"]
        sk_wrap["subagent-delegation /<br/>workflow-discipline /<br/>investigation-protocol (SKILL)"]
        sk_ops["todo / log<br/>(action workflows moved to commands)"]
        sk_migrate["deploy-config / sync-config / review<br/>(repo 项目级, 不部署)"]
    end

    subgraph L4["L4 子代理定义（spawn 时加载，fresh context）"]
        agents["agents/ ×4<br/>architect / engineer / pm / researcher"]
    end

    subgraph L5["L5 命令（/user:* 调用时加载）"]
        cmd_spawn["delegation 簇 ×5<br/>consult / find-my-bugs / handoff /<br/>plan-work / review-pr"]
        cmd_learn["learn-repo 簇<br/>learn-repo 命令"]
        cmd_misc["其余命令 ×10<br/>commit / recover / ..."]
    end

    subgraph L6["L6 支撑资产（被上层 $CLAUDE_CONFIG 引用）"]
        tmpl["templates/ ×10<br/>spec·plan 模板 + learn-repo 提示词"]
        pat["patterns/ ×6<br/>path-mapping-resolution 等"]
        schema["schemas/ ×2"]
        ref["reference/ ×2<br/>learn-repo 检测/内部机制"]
        scripts["scripts/"]
    end

    CLAUDE -->|"@import ×11"| L1
    CLAUDE -.->|"Tier-2 入口引导"| subagents
    sk_wrap -->|Skill 加载| L2
    session -->|"spawn 规则"| agents
    qa -->|"reviewer 选型"| agents
    subagents -->|"spawn 模板/规则"| agents
    cmd_spawn -.-> subagents
    cmd_spawn -.-> pat
    cmd_learn -.-> tmpl
    cmd_learn -.-> pat
    cmd_learn -.-> schema
    cmd_learn -.-> ref
    agents -.->|"仅 researcher → web-search"| websearch
    sk_ops -.->|"identity / session-protocol"| L1
    tmpl -.-> schema
    subagents -.-> pat
```

## 2. 分层说明

| 层 | 内容 | 加载时机 | review 关注点 |
|----|------|---------|--------------|
| **L0** | `CLAUDE.md` | 每次会话 | 优先级链是否仍反映真实优先级；@import 列表与 Tier-1 实际文件一致 |
| **L1** | Tier-1 memory ×11 | 每次会话（常驻） | 规则是否过期（环境已变）；体量（always-on 参考线；50KB 为拍定值，未实测，见 DESIGN §9-19） |
| **L2** | Tier-2 memory ×3 | Skill 触发时 | 与 Tier-1 的 yield 关系是否清晰；subagents.md 是语义/加载枢纽（identity.md 扇入最高） |
| **L3** | Skill 加载器 ×3 + 运维 skill ×9（deploy-config / sync-config / review 在 `.claude/skills/` 项目级，退出部署面——2026-10-24 架构决策） | 按需 | 加载器与 Tier-2 一一对应；运维 skill 的路径/身份引用 |
| **L4** | agents/ ×4 | spawn 时（fresh context） | 角色定义自包含性；与 spawn prompt 的分工（文件=who，prompt=what） |
| **L5** | commands/ ×16 | `/user:*` 调用时 | 对 subagents/patterns 的引用是否仍有效；learn-repo 簇资产闭环 |
| **L6** | templates / patterns / schemas / reference / scripts | 被 $CLAUDE_CONFIG 引用 | 模板与引用方的一致性；无主文件（见 §5） |

## 3. 枢纽节点（按扇入排序）

改动这些文件前先想清楚涟漪范围：

| 文件 | 被引用次数 | 引用方 |
|------|-----------|--------|
| `memory/identity.md` | ~22 | 7 commands + 5 memory + 5 skills + patterns/path-mapping-resolution + deploy-config + env-variables + README + CLAUDE.md @import |
| `memory/subagents.md` | **~18** | 6 memory（5 Tier-1 + workflow-discipline）+ 6 commands + 3 skills + deploy-config + 2 templates（reviewer-spawn、spec-template）+ CLAUDE.md |
| `patterns/path-mapping-resolution.md` | 7 | subagents + 6 个命令（跨设备路径解析，全配置共用） |
| `memory/session-protocol.md` | ~7 | project-conventions、subagents、todo、deploy-config、bootstrap-project、+@import |
| `memory/quality-assurance.md` | ~8 | git-conventions、subagents、workflow-discipline、commit、3 个 templates（plan、reviewer-spawn、spec）、+@import |
| `memory/error-handling.md` | ~5 | subagents、quality-assurance、investigation-protocol（memory 与 skill）、+@import |

## 4. 推荐 review 顺序

> **实际执行采用剥叶法**（只 review 当前叶子，剔除后选与上一篇最相关的下一个）——纪律与进展见 `records/REVIEW-2026-10-23.md`。下表保留为参考：枢纽扇入数据仍有效。

原则：**被依赖者先于依赖者**（upstream first）；扇入最高的枢纽尽早看，因为它定义下游语义。

| 序 | 对象 | 理由 |
|----|------|------|
| 1 | `CLAUDE.md` | 入口 + 优先级链，是所有规则冲突的裁决依据 |
| 2 | `memory/subagents.md` | 语义/加载枢纽：delegation 规则、spawn 模板、model selection 的单一来源（扇入王 identity.md 见 §3） |
| 3 | Tier-1 ×11，顺序由 `manifest.yaml`（`content.principles.tier1`）决定：security → refusal-protocol → quality-assurance → error-handling → git-conventions → project-conventions → session-protocol → identity → user-profile → knowledge-boundary → web-search | 与 CLAUDE.md 声明的优先级一致；先看高优先级，低优先级文件的让步规则才有语境 |
| 4 | Tier-2 其余 ×2（workflow-discipline、investigation-protocol）+ 对应 3 个 skill 加载器 | 加载器只是壳，和被加载文件一起看 |
| 5 | `agents/` ×4 | 角色定义（本地自有资产）。已知待办：见 §6 |
| 6 | `commands/` 按簇：delegation 簇 ×5 → learn-repo 簇 → 其余 ×12 | delegation 簇依赖 subagents.md（已review）；learn-repo 簇连模板一起看 |
| 7 | `skills/` 运维 ×9 | 依赖 identity/session-protocol（已review） |
| 8 | `deploy-config`（现 `.claude/skills/`，repo 项目级） | 元流程，引用面最广，最后看 ✅ 已 review（五十四） |
| 9 | L6 支撑资产：templates → patterns → schemas → reference → scripts → `settings.json.template` | 纯被引用方 |
| — | `records/`、`_retired/`、`docs/` | 历史归档与跟踪文档，**不 review**，考古时读 |

## 5. 无主/待清理资产

| 资产 | 状态 |
|------|------|
| ~~`patterns/{ado-pr-api,github-pr-api}-patterns.md`、`pr-pattern-analysis-prompts.md`、`lint-detection.yaml`~~ | ✅ 全部归档 `_retired/patterns/`（2026-10-24，用户决策）：pr-pattern 族消费者 `/learn-pr-patterns` 从未迁移；lint-detection 自述服务 learn-repo 但 learn-repo.md 零引用（lint 提取实际走 manifest/quick-reference/package.json 路线）——"orphan ×4" 清零。records/REVIEW-2026-10-23.md·orphan 处置节 |
| ~~`config.json`~~ | ✅ 已归档 `_retired/`（2026-10-25，CJ-1 结项）：早期配置遗留物，活树零功能消费者（grep 实证）；JSON 无注释语法，`_retired/README.md` 索引行即标记 |
| `commands/recover.md` 中 `scripts/analysis/metrics.py`、`archive/skills-retired/session-trace` 中 `skill-creator` | 示例文本，非真引用（已核实）——review 时勿误判为断链 |

## 6. 已知待办（本图相关）

- ~~agents ×4 的 "Edit Tool Reliability"/"Context Awareness" 两节四处重复~~ ✅ 2026-10-23 统一重写 + sync marker（records/REVIEW-2026-10-23.md·八）
- ~~`quality-assurance.md` 缺 Reviewer Spawn Template（spawn prompt 契约的权威来源）~~ ✅ 2026-10-24 QAREF 落地（QA 正文内嵌）后又移至 `templates/reviewer-spawn-template.md`（常驻层压缩批，QA 留指针——templates/ 为权威来源，by design）
- ~~`agents/architect.md` Priorities 与 Evaluation Framework 不一致~~ ✅ 2026-10-23（同记录·五）
- ~~"Context Awareness" 的主会话崩溃说法 + 病句~~ ✅ 2026-10-23 已重写为校准措辞；E3 实验可选精化

落实详情见 `records/REVIEW-2026-10-23.md`。
