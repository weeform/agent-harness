# Investigation Protocol

Rules for debugging cross-component and system-level issues. Complements `error-handling.md` (which covers single-component code errors).

**When to use this protocol:** The problem spans multiple components, services, or layers — not a single function throwing an exception. Symptoms include: "it works in environment A but not B", "the output is wrong but the code looks right", "it worked yesterday".

---

## Rule 1: Draw the Data Flow First

Before forming any hypothesis, map the complete data flow from input to observed symptom.

```
[Source] → [Component A] → [Component B] → ... → [Observed Symptom]
```

For each hop:
1. **Verify the actual mechanism** — don't infer from names. A "proxy" might not be an HTTP proxy. A "cache" might not cache what you think.
2. **Confirm data transformation** — what goes in, what comes out, what changes.
3. **Mark unknowns explicitly** — "I don't know how Component B transforms the data" is useful; silently assuming it's a pass-through is dangerous.

**Anti-pattern:** Jumping to "Component C is probably the problem" without verifying what Components A and B actually do.

---

## Rule 2: Conclusions Don't Exceed Verification Scope

Only claim what you've actually tested.

| Verified | Valid Conclusion | Invalid Conclusion |
|----------|------------------|--------------------|
| Path A works | "Path A works" | "The backend works" |
| Config X fixes the error | "Config X fixes the error" | "The root cause was config X" (correlation ≠ causation) |
| Component B returns correct data | "Component B is not the problem" | "Everything upstream of B is fine" |

**Practical rule:** If you tested 1 path through the system, you can only conclude about that 1 path. Multiple paths require at least 2 verified paths before generalizing.

**Negative conclusions need full evidence:** claims like "nothing references X" / "X doesn't exist" require an exhaustive search. Verify the result set was not truncated (`head`-limited output proves only what was shown) — count with `grep -c` / `wc -l` before concluding absence.

**Anti-pattern:** "I tested via CLI and it works, so the backend is fine" — when the failure is in the VS Code → MCP → executor path, which was never tested.

---

## Rule 3: Trace Information Flow Before Guessing Root Cause

When the output is wrong, resist the urge to ask "why is the output wrong?" Instead ask:

1. **What is the input?** — Verify the actual input, not what you think it should be.
2. **How is the input constructed?** — Trace the assembly path.
3. **Where does the input diverge from expectation?** — This is where the bug lives.

```
Wrong output
  ↑ Don't start here

Right approach:
  Input → [How constructed?] → [Where does it diverge?] → Root cause
```

**Anti-pattern:** "The action name is wrong in the output, so the LLM must be generating wrong names" — when the actual issue was that the prompt never included correct action names (input problem, not output problem).

---

## Rule 4: Forced Comparison Testing

When you find a suspicious factor, don't just test with it — find a comparison condition.

| Suspicious Factor | Comparison Test |
|-------------------|-----------------|
| "Proxy X might be stripping headers" | Send same request with and without proxy — compare responses |
| "Environment variable Y might be wrong" | Check value in working env vs failing env |
| "Config Z might have changed" | Diff current config with last known good |
| "Component version might matter" | Test with old version vs new version |

**One comparison test is worth ten single-path analyses.**

**Practical checklist:**
- Can I find an environment where this works? → Compare with failing environment.
- Can I reproduce with a minimal example? → Isolate the variable.
- Can I toggle the suspicious factor on/off? → Confirm causation.

**Anti-pattern:** "I suspect the proxy is the problem" → spend 2 hours reading proxy code → find nothing → still don't know. Instead: bypass the proxy, run the same request directly — 5 minutes to confirm or eliminate.

---

## Integration

### With error-handling.md

`error-handling.md` applies to **single-component errors** — a function throws, a build fails, a test breaks. Use the hypothesis → verify → fix cycle.

`investigation-protocol.md` applies to **cross-component mysteries** — the system misbehaves but no single component is obviously broken. Use data flow mapping → scoped conclusions → information tracing → comparison testing.

**When both apply:** Start with this protocol to locate which component is broken, then switch to error-handling.md to fix it.

### With subagents

When delegating investigation tasks, include in the prompt:

```
Investigation rules:
1. Before hypothesizing, draw the data flow from input to symptom.
2. Don't conclude beyond what you've verified — if you tested one path, only conclude about that path.
3. Trace information flow (what's the input? how is it built?) before guessing why the output is wrong.
4. When you find something suspicious, find a comparison condition to confirm/eliminate it.
```
