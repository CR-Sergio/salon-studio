"use client";

import { useSyncExternalStore } from "react";
import { currentTheme, onThemeChange, setTheme } from "@/lib/theme";

export function ThemeToggle({ className = "" }: { className?: string }) {
  const theme = useSyncExternalStore(onThemeChange, currentTheme, () => "light" as const);
  const toggle = (button: HTMLElement) => {
    const apply = () => setTheme(theme === "dark" ? "light" : "dark");
    if (!document.startViewTransition || matchMedia("(prefers-reduced-motion: reduce)").matches) return apply();
    const r = button.getBoundingClientRect();
    const [x, y] = [r.x + r.width / 2, r.y + r.height / 2];
    const radius = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
    for (const [name, value] of [["x", x], ["y", y], ["r", radius]] as const) document.documentElement.style.setProperty(`--reveal-${name}`, `${value}px`);
    document.startViewTransition(apply);
  };
  return (
    <button type="button" aria-label="Modo oscuro" aria-pressed={theme === "dark"} title={theme === "dark" ? "Cambiar a modo claro" : "Cambiar a modo oscuro"}
      onClick={(e) => toggle(e.currentTarget)} className={`grid h-touch w-touch shrink-0 place-items-center rounded-full transition ${className}`}>
      <span className="material-symbols-outlined text-xl" aria-hidden>{theme === "dark" ? "light_mode" : "dark_mode"}</span>
    </button>
  );
}
