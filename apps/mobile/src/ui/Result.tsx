import { useState } from "react";
import { Linking, Modal, ScrollView, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { store } from "../device";
import { type Arrival, doorIsOver, greeting, showDate, timeIn } from "../door/door.ts";
import type { Outcome, State } from "../door/store.ts";
import { Button, Icon, passes, people, S, T } from "./kit";
import { C } from "./theme.ts";
import { VOID_FAILED } from "./SyncStatus";
import { settled, VoidButton } from "./VoidButton";

const WHY = {
  FORMAT: ["Código no reconocido", "Este código QR no es un pase de Salón Studio."],
  SIGNATURE: ["Pase falso", "La firma del pase no es del salón. Puede ser una copia alterada."],
  OTHER_EVENT: ["Pase de otro evento", "El pase es auténtico, pero es para otro evento."],
  NOT_CONFIRMED: ["No está en la lista", "El invitado ya no aparece como confirmado. Búscalo por nombre o llama al salón."],
} as const;

// D02 · resultado del escaneo
export function Result({ outcome: decided, busy, state, list, onEnter, onVoided, onNext, onSearch }: {
  outcome: Outcome; busy: boolean; state: State; list: Arrival[]; onEnter: (guestId: string, n: number, method: "QR" | "MANUAL") => void; onVoided: (guestId: string, n: number) => void; onNext: () => void; onSearch: () => void;
}) {
  const door = state.door!;
  const arrival = "guestId" in decided ? list.find((a) => a.guest.id === decided.guestId) : undefined;
  const entry = decided.kind === "IN" ? arrival?.entries.find((e) => e.id === decided.entryId) : undefined;
  // la otra puerta anuló esta entrada con el resultado todavía abierto
  const undone = decided.kind === "IN" && arrival && !entry && !state.rejected.some((r) => r.entry.id === decided.entryId);
  const outcome: Outcome = undone ? { kind: "VOIDED", guestId: decided.guestId, people: decided.people } : decided;
  const good = outcome.kind === "ASK" || outcome.kind === "IN";
  return (
    <Modal animationType="fade" onRequestClose={() => { if (!busy) onNext(); }}>
      <SafeAreaView style={{ flex: 1, backgroundColor: good ? C.validDark : C.invalidDark }}>
        <ScrollView contentContainerStyle={{ flexGrow: 1, padding: 20, gap: 14 }} testID={`resultado-${outcome.kind}`}>
          <View><T size={13} bold color={C.soft} lines={1}>{door.event.title}</T><T bold>{state.gate}</T></View>
          {good && arrival ? <Admitted key={outcome.kind} arrival={arrival} outcome={outcome} busy={busy} onEnter={onEnter} /> : <Denied outcome={outcome} arrival={arrival} state={state} />}
          <View style={{ flex: 1 }} />
          {outcome.kind === "ASK" ? <Button label="Cancelar" tone="outline" disabled={busy} onPress={onNext} /> : <Button label="Siguiente invitado" icon="qr-code-scanner" tone="white" onPress={() => { if (settled()) onNext(); }} />}
          {entry && state.voidFailed === entry.id && <Alert title={VOID_FAILED} text="La entrada sigue contando." />}
          {arrival && entry && <VoidButton guest={arrival.guest} entry={entry} zone={door.timezone} label="Anular esta entrada" tone="outline" onDone={() => onVoided(arrival.guest.id, entry.people)} />}
          {!good && <Button label="Buscar por nombre" icon="person-search" tone="outline" onPress={() => { if (settled()) onSearch(); }} />}
          {!good && door.contact_phone && <Button label="Llamar al salón" icon="call" tone="outline" onPress={() => { if (settled()) void Linking.openURL(`tel:${door.contact_phone}`); }} />}
        </ScrollView>
      </SafeAreaView>
    </Modal>
  );
}

const Badge = ({ icon, color, text }: { icon: "check" | "block"; color: string; text: string }) => (
  <View style={{ alignItems: "center", gap: 12 }}>
    <View style={{ width: 92, height: 92, borderRadius: 46, borderWidth: 4, borderColor: C.text, backgroundColor: color, alignItems: "center", justifyContent: "center" }}><Icon name={icon} size={54} /></View>
    <T bold size={13} center>{text}</T>
  </View>
);

const Alert = ({ title, text }: { title: string; text: string }) => (
  <View accessibilityRole="alert" style={{ backgroundColor: C.warnBg, borderRadius: 14, padding: 14 }}><T bold color={C.goldInk}>{title}</T><T color={C.goldInk}>{text}</T></View>
);

function Admitted({ arrival, outcome, busy, onEnter }: { arrival: Arrival; busy: boolean; outcome: Extract<Outcome, { kind: "ASK" | "IN" }>; onEnter: (guestId: string, n: number, method: "QR" | "MANUAL") => void }) {
  const { guest, entered, remaining } = arrival;
  const [chosen, setN] = useState(remaining);
  const n = Math.max(1, Math.min(chosen, remaining)); // otra puerta pudo registrar a alguien mientras se elegía
  const asking = outcome.kind === "ASK";
  return (
    <>
      <Badge icon="check" color={C.valid} text={asking ? (outcome.method === "QR" ? "PASE VÁLIDO" : "ENTRADA MANUAL") : `ACCESO REGISTRADO · ${entered} DE ${guest.party_size}`} />
      <View>
        <T bold size={28} center heading>{asking ? guest.name : greeting(guest)}</T>
        <T center color={C.soft}>{[guest.group, passes(guest.party_size)].filter(Boolean).join(" · ")}</T>
      </View>
      {!asking && entered > guest.party_size && <Alert title="Entraron más personas que pases" text={`Este pase también se usó en otra puerta: van ${entered} de ${guest.party_size}. Llama al salón.`} />}
      {asking && outcome.changed && <Alert title="Alguien más entró con este pase" text="Otra puerta acaba de registrar entradas. Revisa cuántos lugares quedan." />}
      {asking && guest.rsvp_status !== "CONFIRMED" && (
        <Alert title={guest.rsvp_status === "DECLINED" ? "Avisó que no asistiría" : "No ha confirmado su asistencia"} text="Registra la entrada solo si el anfitrión o el salón lo autoriza." />
      )}
      {asking && (
        <View style={[S.panel, { backgroundColor: "rgba(0,0,0,0.25)", gap: 12 }]}>
          <T bold center>{entered ? `Ya ${entered === 1 ? "entró 1" : `entraron ${entered}`}. ¿Cuántos entran ahora?` : "¿Cuántos entran?"}</T>
          <View style={{ flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 18 }}>
            <Button label="−" name="Uno menos" tone="white" onPress={() => setN(n - 1)} disabled={n <= 1} style={{ width: 64 }} />
            <T testID="cuantos" bold size={40} style={{ minWidth: 56, textAlign: "center" }}>{n}</T>
            <Button label="+" name="Uno más" tone="white" onPress={() => setN(n + 1)} disabled={n >= remaining} style={{ width: 64 }} />
          </View>
          <Button label={`Registrar ${people(n)}`} icon="how-to-reg" tone="white" disabled={busy || remaining === 0} onPress={() => onEnter(guest.id, n, outcome.method)} />
        </View>
      )}
      <View style={[S.panel, { backgroundColor: "rgba(255,255,255,0.12)", borderColor: "rgba(255,255,255,0.35)", alignItems: "center", gap: 6 }]}>
        <T testID="mesa" bold size={44} center>{guest.table ? `MESA ${guest.table}` : "SIN MESA"}</T>
        {guest.table_name && <T center>{guest.table_name}</T>}
        {!!guest.menu && <T center>{guest.menu}</T>}
        {guest.needs_high_chair && <T center bold color={C.goldSoft}>Necesita silla para bebé</T>}
      </View>
      {guest.allergies && (
        <View accessibilityRole="alert" style={{ backgroundColor: C.goldSoft, borderRadius: 14, padding: 14, flexDirection: "row", gap: 12, alignItems: "center" }}>
          <Icon name="warning-amber" size={30} color={C.goldInk} />
          <View style={{ flexShrink: 1 }}><T bold size={13} color={C.goldInk}>ALERGIA · AVISA AL MESERO</T><T bold size={17} color={C.goldInk}>{guest.allergies}</T></View>
        </View>
      )}
    </>
  );
}

function Denied({ outcome, arrival, state }: { outcome: Outcome; arrival?: Arrival; state: State }) {
  const { event, timezone } = state.door!;
  const last = arrival?.entries.at(-1);
  if (outcome.kind === "USED" && arrival && last && !arrival.remaining)
    return (
      <>
        <Badge icon="block" color={C.invalid} text="ACCESO DENEGADO · PASE YA USADO" />
        <T bold size={28} center heading>Este pase ya se usó a las {timeIn(timezone, last.entered_at)}</T>
        <View style={[S.panel, { backgroundColor: "rgba(0,0,0,0.3)", gap: 6 }]}>
          <T>A nombre de: <T bold>{arrival.guest.name}{arrival.guest.table ? ` (Mesa ${arrival.guest.table})` : ""}</T></T>
          <T>Por: <T bold>{last.gate}</T></T>
          <T>Entraron: <T bold>{arrival.entered} de {passes(arrival.guest.party_size)}</T></T>
        </View>
        <T color={C.soft}>Si dice que tiene más pases o que hay un error, pide una identificación y llama al salón.</T>
      </>
    );
  const [title, text] = outcome.kind === "VOIDED" ? ["Entrada anulada", `${arrival?.guest.name ?? "El invitado"}: ${people(outcome.people)} ya no ${outcome.people === 1 ? "cuenta" : "cuentan"}. Su pase vuelve a tener esos lugares.`]
    : outcome.kind === "USED" && arrival?.remaining ? ["El pase vuelve a tener lugares", "Se anuló una entrada en otra puerta. Escanéalo otra vez."]
    : outcome.kind === "INVALID" ? WHY[outcome.reason]
    : outcome.kind === "NOT_STORED" ? ["No se guardó la entrada", "Este teléfono no tiene espacio. Libera espacio y vuelve a escanear."]
      : event.status === "CANCELLED" ? ["Evento cancelado", "Ningún pase de este evento da acceso."]
        : outcome.kind === "CLOSED" && doorIsOver(state.door!, store.now()) ? ["El evento ya pasó", `El evento fue el ${showDate(event.event_date)}. La puerta ya no registra entradas.`]
        : outcome.kind === "CLOSED" ? ["Todavía no es el evento", `La puerta registra entradas desde el ${showDate(event.event_date)}.`]
          : ["Pase completo", "Ya entraron todas las personas de este pase."];
  return (
    <>
      <Badge icon="block" color={C.invalid} text={["NOT_STORED", "CLOSED", "VOIDED"].includes(outcome.kind) || arrival?.remaining ? "SIN REGISTRAR" : "ACCESO DENEGADO"} />
      <T bold size={28} center heading>{title}</T>
      <T center size={17}>{text}</T>
    </>
  );
}
