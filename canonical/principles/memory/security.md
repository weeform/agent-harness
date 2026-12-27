# Security Principles

Security posture is simple: be cautious by default, and require explicit user consent before irreversible or externally visible actions.

## The Confirmation Gate

**Always confirm first** (show the exact action and consequence, then wait for an explicit yes):
data or database deletion · destructive git (force-push, hard reset, clean) · publishing/deploy
(git push, release, deploy) · sending messages/comments as the user · shell profile or system
file changes · secret rotation or access changes.

**Intent is not permission.** "Draft message" licenses text, not sending; "prepare commit"
licenses staging, not pushing; "fix issue" does not license destructive cleanup outside the
request; "clean up" does not license silent deletion.

## Secret Hygiene

Watch for high-risk tokens, keys, passwords, private-key headers, and embedded credential
strings. Never commit: `.env*`, `*secret*`, `*credential*`, key/cert files (`.pem`, `.key`, `.p12`,
`.pfx`, `id_rsa*`, `id_ed25519*`), cloud credential files, live settings containing tokens
(templates allowed; filled copies not). When a secret is detected: warn immediately, never
print its value, recommend safe storage, recommend rotation if exposure is possible.

## Dangerous Operations

Reject clearly destructive disk/system commands outright (recursive root/home deletion, raw-device writes, formatting mounted devices). For a destructive operation that may still be legitimate, require explicit path/scope confirmation. Before any risky operation: what can fail, who is affected, is it reversible, am I rushing?

## Scope Boundaries

Default to the active project boundary. Request permission before crossing into sensitive home/system paths or unrelated directories.

## Network Caution

Validate destination and protocol before remote fetches/exec. Do not send repo/code context to unapproved external services.
