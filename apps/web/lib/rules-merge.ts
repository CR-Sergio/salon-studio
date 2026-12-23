// Dos personas pueden editar las reglas a la vez (el salón en A07 y la plataforma): al guardar se parte de lo que hay en ese momento.
import type { BusinessRules } from "@/lib/api";

type Key = keyof BusinessRules;
// Se validan juntos: si otra persona movió uno, el conjunto que ve quien guarda ya no es el que quedaría
const TOGETHER: Key[][] = [
  ["deposit_percentage", "second_payment_percentage", "final_payment_percentage"],
  ["second_payment_days_before", "final_payment_days_before"],
];
const value = (v: unknown) => (typeof v === "string" && v !== "" && !Number.isNaN(Number(v)) ? Number(v) : v);
const same = (a: unknown, b: unknown) => JSON.stringify(value(a)) === JSON.stringify(value(b));

/** Lo mío sobre lo que hay ahora. `conflicts`: lo que cambié y otra persona también; ahí queda lo de la otra persona. */
export function mergeRules(mine: BusinessRules, base: BusinessRules, now: BusinessRules) {
  const moved = (k: Key) => !same(now[k], base[k]);
  const changed = (Object.keys(mine) as Key[]).filter((k) => k !== "updated_at" && !same(mine[k], base[k]));
  const conflicts = changed.filter((k) => !same(mine[k], now[k]) && (TOGETHER.find((g) => g.includes(k)) ?? [k]).some(moved));
  const kept = changed.filter((k) => !conflicts.includes(k));
  return { rules: { ...now, ...Object.fromEntries(kept.map((k) => [k, mine[k]])) } as BusinessRules, conflicts };
}

/** En centésimas: 33.3 + 33.4 + 33.3 con decimales de máquina no da 100. */
export const paymentsSum = (r: BusinessRules) =>
  [r.deposit_percentage, r.second_payment_percentage, r.final_payment_percentage].reduce((sum, v) => sum + Math.round(Number(v) * 100), 0) / 100;
