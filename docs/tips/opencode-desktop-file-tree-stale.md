# OpenCode Desktop — file tree does not refresh when files change outside the app

**Status:** verified 2026-10-28 on OpenCode Desktop 2.2.0, Windows 11.
**Scope:** upstream gap — **no local fix**; workaround below. Re-check after Desktop updates.

## Problem

Files added or deleted outside OpenCode (shell, agent, external editor) stay wrong in the right-hand
file tree:

- a deleted file keeps its row, and clicking it fails with "file not found";
- a new directory (for example `docs/tips/`) is missing;
- the tree only corrects itself after the Files tab is closed and reopened (remounted).

## Root cause (verified against the app bundle and the running server)

- The tree refreshes a directory only when it receives a `filesystem.changed` event; the handler reloads
  the affected open file and calls `refreshDir(parent)`.
- The server emits that event only for paths registered through `POST /api/experimental/fs/watch`, which
  is documented as "watch one file … for 24 hours" (experimental).
  Probed on 2.2.0: watching `docs/tips` (a directory) returns `404 FileNotFoundError`; watching
  `docs/tips/README.md` returns `204`, and a write to that file emits `filesystem.changed` with the
  absolute path. Directories cannot be watched.
- The app registers watches only for **opened files** (`files.opened().forEach(watch)` when the server
  connects). It never watches directories, so changes to files that are not open produce no event.
- There is no user-facing refresh action for the tree. The file model does expose
  `tree.refresh(path)` (`listDir(path, {force:true})`), but it is internal: the plugin `FileTree`
  contract can only render `Tree`/`List`, not refresh the app's store.

Net effect: without an event the tree serves cached directory listings until the component remounts.

## Workaround (verified)

Remount the tree:

1. Close the Files tab and open it again (user-verified on 2.2.0) — the reliable fix.
2. Equivalent alternatives: toggle **View → Toggle File Tree** off and on, or reload the window
   (**View → Reload**) when the surrounding UI state does not matter. ⚠️ inferred — both force the same
   remount path but were not individually re-verified.
3. Collapsing and re-expanding the parent folder is **not** a reliable refresh: the directory store
   serves cached children unless the refresh is forced. ⚠️ inferred from `listDir` semantics.

## Rejected approaches (tried 2026-10-28, do not repeat)

- **Reopen the file browser launcher tab** (`ctx.layout.close/open("file:open")`): the directory cache lives on
  the session screen, not the tab, so the tree keeps its stale listing; with no stored launcher it instead
  opens a duplicate "Open file" tab.
- **Settings round-trip with a synthetic `Escape`**: the app ignores untrusted keyboard events, so the
  Settings page stays open (`ctx.router.path()` stays `/settings`).
- **Settings round-trip via `ctx.commands.run("common.goBack")`**: this does return and does refresh the
  tree, but the remount folds every expanded folder back to the root — the state loss makes it worse than
  the manual workaround. Rejected by the user. (Synthetic `window.history.back()` was not tried.)

## Upstream fix needed

The existing event handler is already correct; what is missing is a producer for changes in files nobody
opened. Either of these closes the gap:

- directory watches (recursive where the platform allows) that map child changes to
  `filesystem.changed`, or
- polling the directories the tree has loaded and forcing `listDir` when their signature changes.

Until then, no plugin can repair this cleanly: the built-in tree store is not exposed to plugins, and the
only route-based remount resets the tree's expanded state.
