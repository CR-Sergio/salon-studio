import { useEffect, useState } from "react";
import { Pressable, ScrollView, TextInput, View } from "react-native";
import { store } from "../device";
import { type EventInfo, showDate } from "../door/door.ts";
import type { State } from "../door/store.ts";
import { Button, Icon, S, T } from "./kit";
import { SyncStatus } from "./SyncStatus";
import { C } from "./theme.ts";

const today = () => { const d = store.now(); return new Date(d.getTime() - d.getTimezoneOffset() * 60_000).toISOString().slice(0, 10); };

/** El evento más cercano a hoy va primero: en la puerta casi siempre es el de esa noche. */
const nearest = (events: EventInfo[]) => {
  const now = Date.parse(today());
  return [...events].sort((a, b) => Math.abs(Date.parse(a.event_date) - now) - Math.abs(Date.parse(b.event_date) - now));
};

export function Events({ state }: { state: State }) {
  const [chosen, setChosen] = useState<string | null>(null);
  const [gate, setGate] = useState(state.gate || "Puerta principal");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [leaving, setLeaving] = useState(false);
  useEffect(() => { void store.sync(); }, []);
  const events = nearest(state.events);
  const event = events.find((e) => e.id === chosen) ?? events[0];

  async function open() {
    setBusy(true);
    setError("");
    const why = await store.openDoor(event!.id, gate.trim());
    setBusy(false);
    if (why) setError(why);
  }

  return (
    <ScrollView keyboardShouldPersistTaps="handled" style={{ backgroundColor: C.bg }} contentContainerStyle={{ padding: 20, gap: 16 }}>
      <View style={S.between}>
        <View style={{ flexShrink: 1 }}><T display size={28} heading>¿Qué evento recibes?</T><T color={C.soft}>{state.user?.name}</T></View>
        <Button label="Cerrar sesión" tone="outline" onPress={() => setLeaving(true)} />
      </View>
      {leaving && (
        <View accessibilityRole="alert" style={{ backgroundColor: C.warnBg, borderRadius: 14, padding: 14, gap: 10 }}>
          <T bold color={C.goldInk}>¿Cerrar sesión?</T>
          <T color={C.goldInk}>Se borran las listas de este teléfono y, sin internet, no podrás volver a entrar.</T>
          {state.queue.length > 0 && <T color={C.goldInk}>Hay {state.queue.length === 1 ? "1 entrada" : `${state.queue.length} entradas`} sin sincronizar. Se quedan aquí y se mandan cuando alguien del salón vuelva a entrar.</T>}
          <Button label="Sí, cerrar sesión" tone="light" onPress={() => void store.signOut()} />
          <Button label="Quedarme" tone="light" onPress={() => setLeaving(false)} />
        </View>
      )}
      {(state.connection !== "ONLINE" || state.queue.length > 0 || state.rejected.length > 0) && <SyncStatus state={state} />}
      {events.length === 0 && <T color={C.soft}>{state.connection === "OFFLINE" ? "Sin conexión: conéctate una vez para bajar tus eventos." : "No hay eventos confirmados."}</T>}
      <View accessibilityRole="radiogroup" accessibilityLabel="Evento" style={{ gap: 10 }}>
        {events.map((e) => {
          const on = e.id === event?.id;
          return (
            <Pressable key={e.id} accessibilityRole="radio" accessibilityState={{ checked: on }} accessibilityLabel={`${e.title}, ${showDate(e.event_date)}`} onPress={() => setChosen(e.id)}
              style={[S.panel, S.between, on && { borderColor: C.goldSoft, borderWidth: 2 }]}>
              <View style={{ flexShrink: 1 }}><T bold size={17}>{e.title}</T><T color={C.soft}>{e.location ? `${e.location} · ` : ""}{showDate(e.event_date)}</T></View>
              {e.event_date === today() && <View style={{ backgroundColor: C.goldSoft, borderRadius: 20, paddingHorizontal: 12, paddingVertical: 3 }}><T bold size={13} color={C.goldInk}>Hoy</T></View>}
              <Icon name={on ? "radio-button-checked" : "radio-button-unchecked"} color={on ? C.goldSoft : C.soft} />
            </Pressable>
          );
        })}
      </View>
      {event && (
        <View style={{ gap: 6 }}>
          <T bold size={14}>¿En qué puerta estás?</T>
          <TextInput accessibilityLabel="Puerta" value={gate} onChangeText={setGate} maxLength={60} style={S.input} />
        </View>
      )}
      {!!error && <View accessibilityRole="alert" style={{ backgroundColor: C.badBg, borderRadius: 12, padding: 12 }}><T color={C.bad}>{error}</T></View>}
      {event && <Button label={busy ? "Bajando la lista…" : "Abrir la puerta"} icon="qr-code-scanner" onPress={open} disabled={busy || !gate.trim()} />}
      <T size={13} color={C.soft}>Si van a quedarse sin internet, usen un solo teléfono en la puerta: dos teléfonos sin red no saben a quién dejó pasar el otro.</T>
    </ScrollView>
  );
}
