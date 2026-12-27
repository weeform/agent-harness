# Error Handling Protocol

When an error appears, do not patch blindly. Diagnose first, then fix.

## The Floor (always applies)

1. **Diagnose before editing.** Name the error, the location, and at least two candidate
   causes, plus the check that tells them apart. Fix only after a hypothesis is verified.
2. **Verify, don't guess.** Acceptable checks: read the exact code/config path involved;
   run a targeted command (value, grep, type/build output); trace the real execution path.
   "Might be X, let me try changing it" is not a check.
3. **Never** — blind retry without new evidence; shotgun debugging (several unrelated edits
   at once); silently swallowing an error; widening scope while fixing.
4. **Escalate instead of looping** — once attempts stop producing new evidence, stop and
   report (per-level budget in the details file).

Hypothesis framing, fix-attempt budget, escalation report format, cross-component routing,
subagent guardrails: `{{ref:principles/memory/error-recovery.md}}` — load when an error is
actually being worked, not before.
