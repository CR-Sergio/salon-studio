// Autoprueba de las horas en la zona del salón: `npm run check:format`. No depende de la zona de la máquina.
import assert from "node:assert/strict";
import { dateTime, localToday, salonLocalToIso, setSalonTimeZone, time } from "./format.ts";

assert.equal(salonLocalToIso("2027-01-15T18:00"), "2027-01-16T00:00:00.000Z"); // México, UTC-6
assert.equal(dateTime("2027-01-16T00:00:00Z"), "15/01/2027, 18:00");
assert.equal(time("2027-01-16T00:00:00Z"), "18:00");
assert.match(localToday(), /^\d{4}-\d{2}-\d{2}$/);
setSalonTimeZone("America/Tijuana"); // con cambio de horario: UTC-7 en verano, UTC-8 en invierno
assert.equal(salonLocalToIso("2027-07-01T10:00"), "2027-07-01T17:00:00.000Z");
assert.equal(salonLocalToIso("2027-01-01T10:00"), "2027-01-01T18:00:00.000Z");
console.log("format: ok");
