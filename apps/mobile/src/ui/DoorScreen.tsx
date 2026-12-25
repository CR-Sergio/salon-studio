import { useKeepAwake } from "expo-keep-awake";
import { useEffect, useMemo, useRef, useState } from "react";
import { BackHandler, ScrollView, Vibration, View } from "react-native";
import { store } from "../device";
import { arrivals, doorIsOpen, doorIsOver, showDate } from "../door/door.ts";
import type { Outcome, State } from "../door/store.ts";
import { Arrivals } from "./Arrivals";
import { DoorHeader, Notice } from "./DoorHeader";
import { Button } from "./kit";
import { Result } from "./Result";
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
  const list = useMemo(() => arrivals(door, state.queue, state.voids), [door, state.queue, state.voids]);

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
  async function alone(decide: () => Promise<Outcome | null>) {
    if (working.current) return;
    working.current = true;
    setBusy(true);
    try {
      const next = await decide();
      if (next) show(next);
    } finally {
      working.current = false;
      setBusy(false);
    }
  }

  const toSearch = () => { setOutcome(null); setSearching(true); setTab("LIST"); };
  const shut = door.event.status === "CONFIRMED" && !doorIsOpen(door, store.now());

  return (
    <View style={{ flex: 1, backgroundColor: C.bg }}>
      {tab === "SCAN" ? (
        <ScrollView contentContainerStyle={{ padding: 16, gap: 14 }}>
          <DoorHeader state={state} />
          {shut && <Notice text={doorIsOver(door, store.now()) ? `El evento fue el ${showDate(door.event.event_date)}. La puerta ya no registra entradas.` : `El evento es el ${showDate(door.event.event_date)}. Puedes probar los pases, pero no se registran entradas hasta ese día.`} />}
          <Scanner list={list} paused={outcome !== null || busy} checking={busy} onCode={(text) => void alone(() => store.scanned(text))} onSearch={toSearch} />
        </ScrollView>
      ) : (
        <View style={{ flex: 1 }}>
          <View style={{ padding: 16 }}><DoorHeader state={state} /></View>
          <Arrivals state={state} list={list} autoFocus={searching} onManual={(a) => show(store.byHand(a.guest.id))} />
        </View>
      )}
      <View accessibilityRole="tablist" style={{ flexDirection: "row", gap: 10, padding: 10, backgroundColor: C.navy, borderTopWidth: 1, borderColor: C.line }}>
        <Button label="Escanear" icon="qr-code-scanner" tone={tab === "SCAN" ? "gold" : "dark"} selected={tab === "SCAN"} onPress={() => setTab("SCAN")} style={{ flex: 1 }} />
        <Button label="Llegadas" icon="fact-check" tone={tab === "LIST" ? "gold" : "dark"} selected={tab === "LIST"} onPress={() => { setSearching(false); setTab("LIST"); }} style={{ flex: 1 }} />
      </View>
      {outcome && <Result outcome={outcome} busy={busy} state={state} list={list} onEnter={(guestId, people, method) => void alone(() => store.admit(guestId, people, method))} onVoided={(guestId, n) => setOutcome({ kind: "VOIDED", guestId, people: n })} onSearch={toSearch} onNext={() => setOutcome(null)} />}
    </View>
  );
}
