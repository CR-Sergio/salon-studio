import { useState } from "react";
import { View } from "react-native";
import { store } from "../device";
import { timeIn } from "../door/door.ts";
import type { State } from "../door/store.ts";
import { Button, Icon, S, T } from "./kit";
import { SignInSheet } from "./SignInSheet";
import { C } from "./theme.ts";

const REASON: Record<string, string> = { EVENT_CANCELLED: "el evento se canceló", UNKNOWN_GUEST: "ya no está en la lista", EVENT_NOT_TODAY: "es de antes del día del evento" };

export function DoorHeader({ state }: { state: State }) {
  const [signing, setSigning] = useState(false);
  const { event, timezone } = state.door!;
  const waiting = state.queue.length;
  const online = state.connection === "ONLINE";
  const status = { ONLINE: "En línea", OFFLINE: "Sin conexión · lista descargada", SIGNED_OUT: "Sesión vencida · lista descargada", REFUSED: state.refusal }[state.connection];
  return (
    <View style={{ gap: 10 }}>
      <View style={S.between}>
        <View style={{ flexShrink: 1 }}>
          <T bold size={17} heading lines={2}>{event.title}</T>
          <T size={14} color={C.goldSoft} lines={1}>{state.gate}{event.location ? ` · ${event.location}` : ""}</T>
        </View>
        <Button label="Salir" name="Salir de la puerta" icon="door-front" tone="dark" onPress={store.closeDoor} />
      </View>
      <View testID="conexion" accessibilityLiveRegion="polite" style={[S.panel, S.between, { paddingVertical: 10 }]}>
        <View style={[S.row, { flexShrink: 1 }]}>
          <Icon name={online ? "cloud-done" : "cloud-off"} size={20} color={online ? "#4ADE9A" : C.goldSoft} />
          <View style={{ flexShrink: 1 }}>
            <T size={14} bold>{status}</T>
            <T size={13} color={C.soft}>{waiting ? `${waiting === 1 ? "1 entrada" : `${waiting} entradas`} por sincronizar` : state.lastSync ? `Última sincronización ${timeIn(timezone, state.lastSync)}` : "Funciona sin internet"}</T>
          </View>
        </View>
        {state.connection === "SIGNED_OUT" && <Button label="Entrar" tone="dark" onPress={() => setSigning(true)} />}
      </View>
      {event.status === "CANCELLED" && <Notice text="Este evento se canceló. Ningún pase da acceso." />}
      {state.rejected.length > 0 && (
        <View accessibilityRole="alert" style={{ backgroundColor: C.badBg, borderRadius: 12, padding: 12, gap: 8 }}>
          <T bold color={C.bad}>El salón no aceptó {state.rejected.length === 1 ? "una entrada" : `${state.rejected.length} entradas`}</T>
          {state.rejected.slice(0, 5).map((r) => <T key={r.entry.id} color={C.ink}>{r.name || "Invitado"}: {REASON[r.reason] ?? r.reason}</T>)}
          <Button label="Entendido" tone="light" onPress={() => void store.dismissRejected()} />
        </View>
      )}
      {signing && <SignInSheet email={state.user?.email} onClose={() => { setSigning(false); void store.sync(); }} />}
    </View>
  );
}

export const Notice = ({ text }: { text: string }) => <View accessibilityRole="alert" style={{ backgroundColor: C.warnBg, borderRadius: 12, padding: 12 }}><T color={C.goldInk}>{text}</T></View>;
