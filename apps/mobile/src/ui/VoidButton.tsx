import { useState } from "react";
import { View } from "react-native";
import { store } from "../device";
import { type Entry, timeIn } from "../door/door.ts";
import { Button, people, T } from "./kit";
import { C } from "./theme.ts";

// Al anular, los botones cambian bajo el dedo: el segundo toque de un doble toque no debe contestar otra pregunta
const SETTLE_MS = 400;
let changedAt = -Infinity;
const changed = () => { changedAt = performance.now(); };
export const settled = () => performance.now() - changedAt > SETTLE_MS;

/** Anula una entrada, preguntando antes: en la puerta un dedo mal puesto no debe quitar a nadie. */
export function VoidButton({ guest, entry, zone, label, tone, onDone }: {
  guest: { id: string; name: string }; entry: Entry; zone: string; label: string; tone: "light" | "outline"; onDone?: () => void;
}) {
  const [asking, setAsking] = useState(false);
  const ask = (open: boolean) => { if (settled()) { changed(); setAsking(open); } };
  const annul = async () => {
    if (!settled()) return;
    changed();
    if (await store.annul(guest.id, entry.id)) { changed(); onDone?.(); }
  };
  if (!asking) return <Button label={label} name={`${label} de ${guest.name}`} icon="undo" tone={tone} onPress={() => ask(true)} />;
  return (
    <View accessibilityRole="alert" style={{ backgroundColor: C.warnBg, borderRadius: 14, padding: 14, gap: 10 }}>
      <T bold color={C.goldInk}>¿Anular la entrada de {people(entry.people)} de las {timeIn(zone, entry.entered_at)}?</T>
      <T color={C.goldInk}>Deja de contar y su pase vuelve a tener esos lugares.</T>
      <Button label="Sí, anular" tone="light" onPress={() => void annul()} />
      <Button label="No, dejarla" tone="light" onPress={() => ask(false)} />
    </View>
  );
}
