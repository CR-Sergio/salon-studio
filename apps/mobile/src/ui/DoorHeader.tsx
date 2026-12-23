import { View } from "react-native";
import { store } from "../device";
import type { State } from "../door/store.ts";
import { Button, S, T } from "./kit";
import { SyncStatus } from "./SyncStatus";
import { C } from "./theme.ts";

export function DoorHeader({ state }: { state: State }) {
  const { event } = state.door!;
  return (
    <View style={{ gap: 10 }}>
      <View style={S.between}>
        <View style={{ flexShrink: 1 }}>
          <T bold size={17} heading lines={2}>{event.title}</T>
          <T size={14} color={C.goldSoft} lines={1}>{state.gate}{event.location ? ` · ${event.location}` : ""}</T>
        </View>
        <Button label="Salir" name="Salir de la puerta" icon="door-front" tone="dark" onPress={store.closeDoor} />
      </View>
      <SyncStatus state={state} />
      {event.status === "CANCELLED" && <Notice text="Este evento se canceló. Ningún pase da acceso." />}
    </View>
  );
}

export const Notice = ({ text }: { text: string }) => <View accessibilityRole="alert" style={{ backgroundColor: C.warnBg, borderRadius: 12, padding: 12 }}><T color={C.goldInk}>{text}</T></View>;
