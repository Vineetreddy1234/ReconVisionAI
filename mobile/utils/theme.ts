// The web's design tokens (frontend/src/index.css @theme + the Tailwind zinc palette): a charcoal canvas, solid raised
// panels and hairline borders. Status colours are the web's Tailwind shades (emerald, sky, amber, red).
export const colors = {
  background: "#0a0a0b", // --color-canvas
  panel: "#121214", // --color-panel (inputs, nested blocks)
  surface: "#17171a", // --color-surface (cards, sheets)
  surfaceStrong: "#222226", // --color-surface-strong (secondary buttons, selected chips)
  border: "#27272b", // --color-line
  title: "#fafafa", // zinc-50 (page titles)
  text: "#f4f4f5", // zinc-100
  textSoft: "#d4d4d8", // zinc-300 (field labels, body copy)
  textMuted: "#a1a1aa", // zinc-400
  textFaint: "#71717a", // zinc-500
  zinc600: "#52525b",
  zinc950: "#09090b",
  success: "#6ee7b7", // emerald-300
  warning: "#fcd34d", // amber-300
  info: "#7dd3fc", // sky-300
  danger: "#fca5a5", // red-300
  destructive: "#ef4444", // red-500 (confirm buttons)
} as const;

export const fonts = {
  // ponytail: system fonts; the web uses Inter / JetBrains Mono. Bundle them (expo-font) if exact glyphs matter.
  mono: "monospace",
} as const;
