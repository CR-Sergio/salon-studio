// Autoprueba de la combinación de reglas (DEC 23/12/2026): `npm run check:format`.
import assert from "node:assert/strict";
import type { BusinessRules } from "@/lib/api";
import { mergeRules } from "./rules-merge.ts";

const base = {
  deposit_percentage: "30.00", second_payment_percentage: "40.00", final_payment_percentage: "30.00", second_payment_days_before: 30,
  final_payment_days_before: 10, tax_percentage: "16.00", quote_validity_days: 15, custom_holidays: ["02-14"],
} as unknown as BusinessRules;
const merge = (mine: object, now: object) => mergeRules({ ...base, ...mine } as BusinessRules, base, { ...base, ...now } as BusinessRules);

// Campos distintos: quedan los dos
const both = merge({ quote_validity_days: 21 }, { tax_percentage: "8.00" });
assert.deepEqual([both.rules.quote_validity_days, both.rules.tax_percentage, both.conflicts], [21, "8.00", []]);
// El mismo campo, o una lista: gana lo guardado y se avisa
assert.deepEqual(merge({ custom_holidays: ["02-14", "12-12"] }, { custom_holidays: ["02-14", "05-10"] }).conflicts, ["custom_holidays"]);
assert.deepEqual(merge({ custom_holidays: ["12-12"] }, { custom_holidays: ["05-10"] }).rules.custom_holidays, ["05-10"]);
// Los pagos van juntos: 30/50/20 sobre un anticipo que ya es 50 no es lo que se veía
const pay = merge({ second_payment_percentage: "50", final_payment_percentage: "20" }, { deposit_percentage: "50.00", final_payment_percentage: "10.00" });
assert.deepEqual([pay.rules.deposit_percentage, pay.rules.second_payment_percentage, pay.rules.final_payment_percentage], ["50.00", "40.00", "10.00"]);
assert.equal(pay.conflicts.length, 2);
// Los dos pusieron lo mismo, escrito distinto
assert.deepEqual(merge({ tax_percentage: "8" }, { tax_percentage: "8.00" }).conflicts, []);
console.log("rules-merge: ok");
