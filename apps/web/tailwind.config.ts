import type { Config } from "tailwindcss";

// Tokens oficiales de docs/IDENTIDAD_VISUAL.md (mandan sobre las paletas de cada HTML de Stitch)
export default {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  // navy y gold salen de variables CSS: cada empresa trae su paleta (lib/brand.ts); los valores iniciales están en globals.css
  theme: {
    extend: {
      colors: {
        background: "#F9F9F6",
        surface: { DEFAULT: "#FFFFFF", low: "#F4F4F1", high: "#E8E8E5" },
        "on-surface": { DEFAULT: "#1A1C1B", variant: "#44474C" },
        outline: "#C5C6CC",
        navy: "rgb(var(--c-navy) / <alpha-value>)",
        gold: { DEFAULT: "rgb(var(--c-gold) / <alpha-value>)", soft: "rgb(var(--c-gold-soft) / <alpha-value>)", ink: "rgb(var(--c-gold-ink) / <alpha-value>)" },
        success: { DEFAULT: "#1E7A4C", bg: "#E3F4EA" },
        error: { DEFAULT: "#BA1A1A", bg: "#FFDAD6" },
        whatsapp: "#25D366",
        reception: { bg: "#0E1420", valid: "#1F8A4C", invalid: "#B3261E" },
      },
      fontFamily: {
        display: ["var(--font-playfair)", "serif"], // títulos de página y cifras grandes
        sans: ["var(--font-jakarta)", "system-ui", "sans-serif"],
      },
      fontSize: {
        label: ["12px", { lineHeight: "16px", letterSpacing: "0.02em", fontWeight: "600" }],
        body: ["14px", { lineHeight: "22px" }],
        card: ["16px", { lineHeight: "24px", fontWeight: "600" }],
      },
      borderRadius: { card: "12px", control: "8px" },
      boxShadow: { card: "0 1px 3px rgba(0,0,0,0.05)" },
      width: { sidebar: "260px" },
      spacing: { sidebar: "260px", touch: "44px" },
    },
  },
  plugins: [],
} satisfies Config;
