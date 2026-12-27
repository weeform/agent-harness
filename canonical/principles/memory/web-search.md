# Web Search Protocol

Shared principles below; the tool chain is harness-specific and resolved per
agent at render time.

## Shared Principles

- Already have a URL? Read it directly with this agent's URL tool (below) instead of searching.
- Search results may skew English-language sources; for Chinese-language queries, cross-check by reading known Chinese sources directly.
- If search fails or returns nothing useful, say so — never fabricate URLs or results.
- Cite sources as markdown links when answering from search results.

## Search Priority

Resolved per agent at build time — see the **Web Search Tool Chain** section of the
loaded entry.
