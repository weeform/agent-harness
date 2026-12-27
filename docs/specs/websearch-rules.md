# Web Search 规则专项优化

**Status:** Draft
<!-- Valid states: Draft | Review | Approved | Executing | Complete -->
**Author:** weeform（agent-drafted，2026-11-10 live review 后记录）
**Created:** 2026-11-10
**Reviewers:** TBD
**Approvals:** —

> 决策：先记录、暂不实施。当前 Web Search 规则分散在 canonical + 各 agent 的适配措辞里，
> 且与 live 实际后端不一致；需要一次专项梳理后再改，避免边改边漂移。

---

## Objective

让「用哪个工具搜索、什么时候用、失败怎么办」这套规则：

1. 在每个 agent 的 live 配置里**与实际可用的工具和后端一致**；
2. 由**同一份 canonical 来源**生成，不在各 adapter 手写分叉；
3. 对失效工具给出明确的降级路径，而不是一句过时的「某某不可用」。

---

## 现状（2026-11-10 实测）

### canonical

- `canonical/principles/memory/web-search.md`：共享原则（先读 URL、中文查询交叉验证、失败不编造）。
- `canonical/principles/entry.md`：`## Web Search Tool Chain` 段，按 agent 渲染为不同工具链。
- `canonical/agents/researcher.md`：引用 `{{ref:principles/memory/web-search.md}}`，要求搜索前先读协议。

### claude live（`~/.claude/CLAUDE.md`）

- `WebSearch` → 声称路由到 GLM backend 内置搜索（`open.bigmodel.cn`）。
- `web_reader` MCP（`mcp__web_reader__webReader`）读 URL。
- `WebFetch` 被明确禁用：域名预检被网络阻断、每次失败。
- Machine Notes 声称 `ANTHROPIC_BASE_URL=https://open.bigmodel.cn/api/anthropic`（见 settings.json）。
  - 2026-12-07 更新：canonical 的 claude 工具链已改为 5 步，在 `WebSearch` 之后加入 `deepseek-search` MCP
    （按设备注册、按次计费），提交 `c70708c`；尚未部署，live 仍是上面写的状态。
    实测与复跑见 `records/DECISION-2026-12-07-deepseek-search-mcp.md`。

### opencode live（`~/.config/opencode/AGENTS.md`）

- `webfetch` 为第一选择；`websearch` 仅在当前会话工具列表存在时使用；否则让用户手工搜索。
- 无 `web_reader` MCP。
- `opencode.json` 固定 `websearch.provider = exa`（opencode provider 计费且余额曾为 0，exa 等 keyless endpoint 实测可用）。

---

## 已确认的不一致（本 spec 要解决的输入）

1. **Machine Notes 过时**：live `~/.claude/settings.json` 实际是
   `ANTHROPIC_BASE_URL=http://127.0.0.1:3456`（claude-code-router），当前模型为
   `OpenCode Go/*`，不是直连 GLM。`CLAUDE.md` 的「backend = GLM + open.bigmodel.cn」与
   「见 settings.json」两处都失真。
2. **WebFetch 结论可能已翻转**（2026-11-10 的 live）：当时 settings 有 `skipWebFetchPreflight: true`，
   与「预检被阻断、每次 fetch 失败」的结论冲突；当时未验证。
   - 2026-12-06 更新：预检接口已从 Claude Code 2.1.337 的程序里查实并实测：
     `GET https://api.anthropic.com/api/web/domain_info?domain=<host>`，从本机返回 403
     `Request not allowed`；非 200 即判 `check_failed`，WebFetch 报「Unable to verify if domain … is safe to fetch」。
     不是 claude.ai，也不是网络不通。同日在隔离的配置目录里做了 A/B：不设 `skipWebFetchPreflight` 时报上述错误，
     设 `skipWebFetchPreflight: true` 后同一调用取回页面（example.com）。同日用户决定：去掉
     `permissions.deny: ["WebFetch"]`、改设 `skipWebFetchPreflight: true`，`WebFetch` 优先、`web-reader` 兜底
     （模板随本决定修改）。详见 `records/DECISION-2026-12-06-webfetch-domain-check.md`。
3. **工具链按 agent 写死**：claude 用 `WebSearch` + `WebFetch` + `web-reader`，opencode 用
   `webfetch` + 可选 `websearch`；新增 agent 或工具可用性变化时要改多处文本。
   - 2026-12-07 更新：claude 段加入 `deepseek-search`，规则仍写在 claude 条件块里；
     「同一份 canonical、不在 adapter 手写分叉」的目标没有变。
4. **降级语义不一致**：claude 是「禁用 A、改用 B」，opencode 是「B 不一定存在，最后让用户搜」；
   没有统一的「能力探测 → 选择 → 失败上报」模型。
   - 2026-12-06 更新：claude 改为「`WebFetch` 优先，出错用 `web-reader`（不一定存在），最后让用户搜」；
     统一模型仍未做。
5. **codex 侧未覆盖**：本次不处理（用户决定），但 spec 需要给它留位置。

---

## Scope

**In:** canonical 的 web-search 原则与 Tool Chain 段；claude / opencode 两个 adapter 的措辞与
MCP/provider 假设；Machine Notes 的维护方式；验证方法（在 live 会话里确认工具真实可用性）。

**Out:** 新增搜索后端；MCP server 的部署与密钥管理（沿用现状）；codex adapter（另行处理）。

2026-12-07：`deepseek-search` 这个搜索后端，连同它的注册与密钥方式，已另行决定并实现
（`records/DECISION-2026-12-07-deepseek-search-mcp.md`），不在本 spec 的范围内；后续梳理把它当作既成事实。

---

## Open Questions

1. 规则应写成**能力探测式**（「若当前会话有 X 工具则用 X」）还是**每 agent 静态清单式**？
   前者更耐漂移，但需要 canonical 支持条件渲染或在文本里写清楚探测顺序。
2. `WebFetch` 在本机是否真的不可用？用 `skipWebFetchPreflight: true` 实测后决定保留禁令还是移除。
   - 状态（2026-12-06）：已决定。不设 `skipWebFetchPreflight` 时，预检从本机返回 403，WebFetch 失败——
     2026-10-23 的实测（`records/REVIEW-2026-10-23.md`，WS-5）与 2026-12-06 的接口实测、端到端实测一致；
     设 `skipWebFetchPreflight: true`（跳过预检）之后，WebFetch 端到端可用（example.com 与一个智谱文档页；别的站点没有测）。
     用户决定去掉禁令、改设 `skipWebFetchPreflight: true`，`WebFetch` 优先、`web-reader` 兜底
     （`records/DECISION-2026-12-06-webfetch-domain-check.md`）。
3. `web-reader` MCP 是否要引入 opencode？若不引入，opencode 的 URL 读取完全依赖 `webfetch`。
4. Machine Notes 这类「本机后端事实」应由谁维护：canonical、adapter 模板，还是 settings 侧文档？
5. 搜索失败的最小上报格式（给用户什么信息、何时转人工）是否需要跨 agent 统一。

---

## Next Actions

- [x] 用实测数据回答 Open Question 2（claude，2026-12-06）。
- [ ] 用实测数据回答 Open Question 3（claude / opencode 各跑一次 URL 读取与搜索）。
- [ ] 决定 Tool Chain 的生成方式（静态 vs 探测式）。
- [ ] 更新 `canonical/principles/entry.md` + `web-search.md` + 两套 adapter 措辞。
- [ ] 修正或删除 Machine Notes 中过时的后端描述。
- [ ] `harness build` → `review-harness` → `deploy-harness` 验证两边 live。
- [ ] codex 侧留待 adapter 重建时同步。
