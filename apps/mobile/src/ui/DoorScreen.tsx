import { useKeepAwake } from "expo-keep-awake";
import { useEffect, useMemo, useRef, useState } from "react";
import { BackHandler, ScrollView, Vibration, View } from "react-native";
import { store } from "../device";
import { type Arrival, arrivals, doorIsOpen, scan, showDate } from "../door/door.ts";
import type { State } from "../door/store.ts";
import { Arrivals } from "./Arrivals";
import { DoorHeader, Notice } from "./DoorHeader";
import { Button } from "./kit";
import { type Outcome, Result } from "./Result";
import { Scanner } from "./Scanner";
import { C } from "./theme.ts";

export function DoorScreen({ state }: { state: State }) {
  useKeepAwake();
  const [tab, setTab] = useState<"SCAN" | "LIST">("SCAN");
  const [searching, setSearching] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const [busy, setBusy] = useState(false);
  const working = useRef(false);
  const door = state.door!;
  const list = useMemo(() => arrivals(door, state.queue), [door, state.queue]);

  useEffect(() => {
    const back = BackHandler.addEventListener("hardwareBackPress", () => {
      if (tab === "SCAN") return false;
      setTab("SCAN");
      return true;
    });
    return () => back.remove();
  }, [tab]);

  function show(next: Outcome) {
    Vibration.vibrate(next.kind === "ASK" || next.kind === "IN" ? 80 : [0, 200, 120, 200]);
    setOutcome(next);
  }

  /** Uno a la vez: mientras se registra, ni otra lectura ni otro toque cuentan. */
  async function alone(work: () => Promise<void>) {
    if (working.current) return;
    working.current = true;
    setBusy(true);
    await work().finally(() => { working.current = false; setBusy(false); });
  }

  async function register(guestId: string, people: number, method: "QR" | "MANUAL") {
    const r = await store.enter(guestId, people, method);
    void store.sync();
    if (r === "SAVED") return show({ kind: "IN", guestId, people });
    if (r !== "FULL") return show({ kind: r });
    const { door: current, queue } = store.getState();
    const left = current ? arrivals(current, queue).find((a) => a.guest.id === guestId)?.remaining ?? 0 : 0;
    show(left ? { kind: "ASK", guestId, method, changed: true } : { kind: "USED", guestId });
  }

  const enter = (guestId: string, people: number, method: "QR" | "MANUAL") => void alone(async () => {
    await store.refresh();
    await register(guestId, people, method);
  });

  // Lee del store: la cámara web se queda con la primera función que recibe
  function look(text: string) {
    const { door: current, queue } = store.getState();
    return current && { current, r: scan(current, arrivals(current, queue), text) };
  }

  const onCode = (text: string) => void alone(async () => {
    const first = look(text)?.r; // quien acaba de confirmar todavía no está en la lista del teléfono
    if (first?.kind === "VALID" || (first?.kind === "INVALID" && first.reason === "NOT_CONFIRMED")) await store.refresh();
    const seen = look(text);
    if (!seen) return;
    const { current, r } = seen;
    if (r.kind === "INVALID") return show(r);
    const { guest } = r.arrival;
    if (r.kind === "USED") return show({ kind: "USED", guestId: guest.id });
    if (!doorIsOpen(current, store.now())) return show({ kind: "CLOSED" });
    if (guest.party_size === 1) await register(guest.id, 1, "QR");
    else show({ kind: "ASK", guestId: guest.id, method: "QR" });
  });

  const onManual = (a: Arrival) => (doorIsOpen(door, store.now()) ? show({ kind: "ASK", guestId: a.guest.id, method: "MANUAL" }) : show({ kind: "CLOSED" }));
  const toSearch = () => { setOutcome(null); setSearching(true); setTab("LIST"); };
  const early = door.event.status === "CONFIRMED" && !doorIsOpen(door, store.now());

  return (
    <View style={{ flex: 1, backgroundColor: C.bg }}>
      {tab === "SCAN" ? (
        <ScrollView contentContainerStyle={{ padding: 16, gap: 14 }}>
          <DoorHeader state={state} />
          {early && <Notice text={`El evento es el ${showDate(door.event.event_date)}. Puedes probar los pases, pero no se registran entradas hasta ese día.`} />}
          <Scanner list={list} paused={outcome !== null || busy} checking={busy} onCode={onCode} onSearch={toSearch} />
        </ScrollView>
      ) : (
        <View style={{ flex: 1 }}>
          <View style={{ padding: 16 }}><DoorHeader state={state} /></View>
          <Arrivals state={state} list={list} autoFocus={searching} onManual={onManual} />
        </View>
      )}
      <View accessibilityRole="tablist" style={{ flexDirection: "row", gap: 10, padding: 10, backgroundColor: C.navy, borderTopWidth: 1, borderColor: C.line }}>
        <Button label="Escanear" icon="qr-code-scanner" tone={tab === "SCAN" ? "gold" : "dark"} selected={tab === "SCAN"} onPress={() => setTab("SCAN")} style={{ flex: 1 }} />
        <Button label="Llegadas" icon="fact-check" tone={tab === "LIST" ? "gold" : "dark"} selected={tab === "LIST"} onPress={() => { setSearching(false); setTab("LIST"); }} style={{ flex: 1 }} />
      </View>
      {outcome && <Result outcome={outcome} busy={busy} state={state} list={list} onEnter={enter} onSearch={toSearch} onNext={() => setOutcome(null)} />}
    </View>
  );
}
