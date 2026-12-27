# OpenCode Desktop — markdown preview is stuck at 768px

**Status:** verified 2026-11-01 on OpenCode Desktop **2.2.5** (Electron), Windows 11; the 2.2.1 contract below is
unchanged in 2.2.5. Originally written for 2.2.0, re-targeted at 2.2.1.
**Scope:** device-local UI fix; not deployed, not part of `canonical/`.

## Problem

Markdown files opened in the right-hand Review pane render in a column capped at 768px, even after
dragging the chat/preview divider wide. Tables with several columns look cut off or force horizontal
scrolling while most of the pane sits empty.

## Root cause (verified against the app bundle)

The cap is a hard-coded width, not a setting — `opencode.json(c)` / `cli.json` expose no preview-width
key, and the bundle has none either (`markdown_preview`, `limit_content_width`, `previewWidth` = 0 hits
in `resources/app.asar` on 2.2.1).

Where the cap lives changed between releases:

| Version | Cap | Notes |
|---|---|---|
| ≤ 2.2.0 | utility classes `mx-auto w-full max-w-3xl px-8 py-6` on the `ArtifactMarkdown` wrapper | scoped by the `#review-panel` / `#bottom-panel` ids |
| 2.2.1 | CSS on data attributes: `[data-slot=artifact-markdown-content] { width:100%; max-width:768px; margin-inline:auto }`, plus `[data-slot=artifact-markdown-page] { padding:64px clamp(24px,12.5%,134px) }` | component JSX: `<div data-slot="artifact-markdown-page" data-component="document-surface"><div data-slot="artifact-markdown-content"><Markdown/></div></div>` |
| 2.2.5 | **same as 2.2.1** (re-verified against `app.asar` 2.2.5: identical rule and JSX) | the GUI plugin API (`@opencode/plugin/gui`, `gui-experimental`) is still present |

Consequence: a plugin written for 2.2.0 silently stops working after the 2.2.1 upgrade — the utility
class and **both panel ids are gone** (`id="review-panel"`, `id="bottom-panel"` = 0 hits on 2.2.1), so the
whole selector matches nothing while the plugin still loads without error.

Other facts, still true: the pane is resizable (per-side hard minimum 320px); markdown tables sit in
`[data-component=markdown-table]` with `overflow-x:auto`; chat message columns keep their own reading
width, which is why the fix must target artifact (file-preview) slots only.

## Fix

Install the GUI-only plugin from `docs/tips/assets/opencode-wide-preview.cjs`:

```text
~/.config/opencode/plugins/wide-preview/
└── gui-experimental.cjs      # copy of docs/tips/assets/opencode-wide-preview.cjs
```

1. Create the directory and copy the file (no `package.json`, no build step; the directory name is the
   plugin id). **Copy, don't hand-edit:** the installed copy drifts silently — after the 2.2.1 upgrade it
   was still the 2.2.0 version, so the plugin loaded fine and matched nothing. Compare hashes before
   blaming the app:
   `Get-FileHash docs/tips/assets/opencode-wide-preview.cjs`, `Get-FileHash ~/.config/opencode/plugins/wide-preview/gui-experimental.cjs`.
2. Nothing to add to `opencode.json(c)`: `~/.config/opencode/plugins/` is discovered automatically. If
   discovery is disabled, add `"./plugins/wide-preview"` to the global `plugins` array (path resolves
   from the config file).
3. The running app hot-reloads the plugin; no restart needed.

The rule:

```css
/* 2.2.1+ — the app's own styling contract */
[data-slot="artifact-markdown-content"] { max-width: none }
[data-slot="artifact-markdown-page"][data-component="document-surface"] { padding-inline: 32px }
/* ≤ 2.2.0 — fallback, harmless when it matches nothing */
#review-panel .mx-auto.max-w-3xl,
#bottom-panel .mx-auto.max-w-3xl { max-width: none !important }
```

`artifact-markdown-*` slots are used only by the artifact (file preview) viewer, so chat keeps its
reading width without any id/panel scoping.

## Verification

- Bundle evidence (2.2.5, `%LOCALAPPDATA%\Programs\ai.opencode.desktop\resources\app.asar` extracted with
  `npx @electron/asar extract`): `[data-slot=artifact-markdown-content]{width:100%;max-width:768px;margin-inline:auto}`
  and `[data-slot=artifact-markdown-page]{min-height:100%;padding:64px clamp(24px,12.5%,134px)}`; the JSX still
  emits `<div data-slot=artifact-markdown-page data-component=document-surface>`.
- sha256 of `docs/tips/assets/opencode-wide-preview.cjs` equals the installed
  `~/.config/opencode/plugins/wide-preview/gui-experimental.cjs`.
- Server log `~/.local/share/opencode/log/opencode.log`:
  `msg="loading plugin" id="...\plugins\wide-preview" entrypoint=.../gui-experimental.cjs`, and a fresh load
  line after each edit (hot reload), with no error.
- Visual check: a wide markdown table expands with the pane when the divider is dragged; content is no
  longer centred in a 768px column, and chat messages are unchanged.

## Disable / revert

- Temporary: turn `wide-preview` off in **Settings > Extensions > Plugins**, or add `"-wide-preview"` to
  the `plugins` array in `~/.config/opencode/opencode.jsonc`.
- Permanent: delete `~/.config/opencode/plugins/wide-preview/`.

## Caveats

- The GUI plugin API is experimental (`./gui-experimental` export).
- The rule now depends on the `data-slot` attribute names, not classes — an upstream release that renames
  or re-nests those slots silently reverts the effect (this already happened once, 2.2.0 → 2.2.1). Before
  re-fixing, re-grep `app.asar` for `artifact-markdown-content` / `max-width:768px` in the preview CSS.
- Preferred durable alternative: a `FileViewer` GUI plugin (`@opencode/plugin/gui/file`) registered for
  kind `markdown` — more code, but it replaces the renderer instead of patching its CSS.
- No-plugin workarounds: drag the divider up to ~768px (beyond that only margins grow); scroll tables
  horizontally inside their frame; zoom window content with `Ctrl+=` / `Ctrl+-` / `Ctrl+0`
  (`view.zoomIn` / `view.zoomOut` / `view.resetZoom`).
