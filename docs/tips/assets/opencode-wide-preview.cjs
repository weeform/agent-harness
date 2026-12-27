// opencode-wide-preview — a GUI-only local plugin for OpenCode Desktop.
//
// Why: file previews render markdown inside a column capped at 768px, so wide tables
// scroll (or look cut) long before the Review pane is full. This injects one CSS rule
// lifting that cap for the artifact preview only; chat messages keep their reading width.
//
// Targets (in order of survival):
//   2.2.1+  [data-slot=artifact-markdown-content] { max-width:768px } is the cap, and
//           [data-slot=artifact-markdown-page] adds clamp(24px,12.5%,134px) gutters.
//   2.2.0   the cap was the utility class pair `.mx-auto.max-w-3xl` inside #review-panel.
// The data-slot attributes are the app's own styling contract; the class/id selectors are
// kept only as a fallback for older builds.
//
// Install: copy to ~/.config/opencode/plugins/wide-preview/gui-experimental.cjs
// (directory discovery, no package.json, id = directory name `wide-preview`).
// Disable: remove that directory, or add `-wide-preview` to the `plugins` array
// in ~/.config/opencode/opencode.jsonc.
// Verified: 2026-11-01 on Desktop 2.2.5 (2.2.1 contract unchanged) — docs/tips/opencode-desktop-preview-width.md
const { Plugin, Style } = require("@opencode/plugin/gui")

const css = `
  /* wide-preview: let artifact markdown fill the panel (Desktop >= 2.2.1) */
  [data-slot="artifact-markdown-content"] {
    max-width: none !important;
  }
  [data-slot="artifact-markdown-page"][data-component="document-surface"] {
    padding-inline: 32px !important;
  }

  /* wide-preview: fallback for Desktop <= 2.2.0 */
  #review-panel .mx-auto.max-w-3xl,
  #bottom-panel .mx-auto.max-w-3xl {
    max-width: none !important;
  }
`

const definition = Plugin.define({
  setup(ctx) {
    return ctx.add(Style, css)
  },
})

module.exports = { ...definition, default: definition }
