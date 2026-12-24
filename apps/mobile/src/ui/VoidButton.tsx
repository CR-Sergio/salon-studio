import { useState } from "react";
import { View } from "react-native";
import { store } from "../device";
import type { Entry } from "../door/door.ts";
import { Button, people, T } from "./kit";
import { C } from "./theme.ts";

/** Anula una entrada con un segundo toque para confirmar: en la puerta un dedo mal puesto no debe quitar a nadie. */
export function VoidButton({ guest, entry, label, tone, onDone }: {
  guest: { id: string; name: string }; entry: Entry; label: string; tone: "light" | "outline"; onDone?: () => void;
}) {
  const [asking, setAsking] = useState(false);
  const [failed, setFailed] = useState(false);
  const annul = async () => {
    const saved = await store.annul(guest.id, entry.id);
    setAsking(false);
    setFailed(!saved);
    if (saved) onDone?.();
  };
  if (!asking)
    return (
      <>
        <Button label={label} name={`${label} de ${guest.name}`} icon="undo" tone={tone} onPress={() => setAsking(true)} />
        {failed && <T bold color={tone === "light" ? C.bad : C.goldSoft}>No se anuló: este teléfono no tiene espacio.</T>}
      </>
    );
  return (
    <View accessibilityRole="alert" style={{ backgroundColor: C.warnBg, borderRadius: 14, padding: 14, gap: 10 }}>
      <T bold color={C.goldInk}>¿Anular la entrada de {people(entry.people)}?</T>
      <T color={C.goldInk}>Deja de contar y su pase vuelve a tener esos lugares.</T>
      <Button label="Sí, anular" tone="light" onPress={() => void annul()} />
      <Button label="No, dejarla" tone="light" onPress={() => setAsking(false)} />
    </View>
  );
}
