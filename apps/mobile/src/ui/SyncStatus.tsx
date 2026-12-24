import { useState } from "react";
import { View } from "react-native";
import { store } from "../device";
import { timeIn } from "../door/door.ts";
import type { State } from "../door/store.ts";
import { Button, Icon, owed, S, T } from "./kit";
import { SignInSheet } from "./SignInSheet";
import { C } from "./theme.ts";

const REASON: Record<string, string> = { EVENT_CANCELLED: "el evento se canceló", UNKNOWN_GUEST: "ya no está en la lista", EVENT_NOT_TODAY: "es de antes del día del evento", VOID: "la entrada no se anuló, porque el evento ya pasó y la registró otra persona. Avisa al salón" };

export const VOID_FAILED = "No se anuló la entrada: este teléfono no tiene espacio. Libera espacio y vuelve a intentar.";

/** Red, sesión y entradas por mandar. Va en la puerta y en la lista de eventos: lo pendiente no depende de volver a abrir la puerta. */
export function SyncStatus({ state }: { state: State }) {
  const [signing, setSigning] = useState(false);
  const waiting = owed(state.queue.length, state.voids.length);
  const online = state.connection === "ONLINE";
  const list = state.door ? " · lista descargada" : "";
  const status = { ONLINE: "En línea", OFFLINE: `Sin conexión${list}`, SIGNED_OUT: `Sesión vencida${list}`, REFUSED: state.refusal }[state.connection];
  const detail = waiting ? `${waiting} por sincronizar${state.stuck ? `: ${state.stuck}` : ""}`
    : state.door && state.lastSync ? `Última sincronización ${timeIn(state.door.timezone, state.lastSync)}` : "Funciona sin internet";
  return (
    <>
      <View testID="conexion" accessibilityLiveRegion="polite" style={[S.panel, S.between, { paddingVertical: 10 }]}>
        <View style={[S.row, { flexShrink: 1 }]}>
          <Icon name={online ? "cloud-done" : "cloud-off"} size={20} color={online ? "#4ADE9A" : C.goldSoft} />
          <View style={{ flexShrink: 1 }}>
            <T size={14} bold>{status}</T>
            <T size={13} color={C.soft}>{detail}</T>
          </View>
        </View>
        {state.connection === "SIGNED_OUT" && <Button label="Entrar" tone="dark" onPress={() => setSigning(true)} />}
      </View>
      {!!state.voidFailed && (
        <View accessibilityRole="alert" style={{ backgroundColor: C.badBg, borderRadius: 12, padding: 12 }}><T bold color={C.bad}>{VOID_FAILED}</T></View>
      )}
      {state.rejected.length > 0 && (
        <View accessibilityRole="alert" style={{ backgroundColor: C.badBg, borderRadius: 12, padding: 12, gap: 8 }}>
          <T bold color={C.bad}>El salón no aceptó {state.rejected.length === 1 ? (state.rejected[0]!.reason === "VOID" ? "una anulación" : "una entrada") : `${state.rejected.length} registros`}</T>
          {state.rejected.slice(0, 5).map((r) => <T key={r.entry.id} color={C.ink}>{r.name || "Invitado"}: {REASON[r.reason] ?? r.reason}</T>)}
          <Button label="Entendido" tone="light" onPress={() => void store.dismissRejected()} />
        </View>
      )}
      {signing && <SignInSheet email={state.user?.email} onClose={() => { setSigning(false); void store.sync(); }} />}
    </>
  );
}
