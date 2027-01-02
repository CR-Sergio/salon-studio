import type { Config } from "tailwindcss";

// Tokens de docs/IDENTIDAD_VISUAL.md
const token = (name: string) => `rgb(var(--c-${name}) / <alpha-value>)`;
const tone = (name: string) => ({ DEFAULT: token(name), bg: token(`${name}-bg`) });
const brandText = { navy: token("navy-text"), gold: { DEFAULT: token("gold-text"), soft: token("gold-soft-line"), ink: token("gold-ink-text") } };

export default {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}", "./lib/**/*.ts"],
  darkMode: ["selector", '[data-theme="dark"]'],
  theme: {
    extend: {
      colors: {
        background: token("background"),
        surface: { DEFAULT: token("surface"), low: token("surface-low"), high: token("surface-high") },
        "on-surface": { DEFAULT: token("on-surface"), variant: token("on-surface-variant") },
        outline: token("outline"),
        menu: token("menu"),
        navy: token("navy-fill"),
        gold: { DEFAULT: token("gold-fill"), soft: token("gold-soft-fill"), ink: token("gold-ink-fill") },
        "on-gold": token("on-gold"),
        success: tone("success"),
        error: tone("error"),
        rosa: tone("rosa"),
        violeta: tone("violeta"),
        cian: tone("cian"),
        ambar: tone("ambar"),
        whatsapp: "#25D366",
        "on-whatsapp": "#0B2A17",
        reception: { bg: "#0E1420", valid: "#1F8A4C", invalid: "#B3261E" },
      },
      textColor: { ...brandText, gold: { ...brandText.gold, soft: token("gold-soft") } }, // gold-soft como letra va solo sobre el menú o donde siempre es claro
      borderColor: brandText,
      ringColor: brandText,
      accentColor: brandText,
      backgroundColor: { success: { DEFAULT: token("success-fill"), bg: token("success-bg") }, error: { DEFAULT: token("error-fill"), bg: token("error-bg") } },
      fontFamily: {
        display: ["var(--font-hanken)", "system-ui", "sans-serif"],
        sans: ["var(--font-hanken)", "system-ui", "sans-serif"],
        velada: ["var(--font-marcellus)", "Georgia", "serif"],
      },
      fontSize: {
        label: ["13px", { lineHeight: "17px", fontWeight: "500" }],
        body: ["15px", { lineHeight: "22px" }],
        card: ["17px", { lineHeight: "24px", fontWeight: "500" }],
      },
      borderRadius: { card: "18px", control: "12px" },
      boxShadow: { card: "0 1px 2px rgb(17 20 43 / 0.04)" },
      width: { sidebar: "260px" },
      spacing: { sidebar: "260px", touch: "44px" },
    },
  },
  plugins: [],
} satisfies Config;
