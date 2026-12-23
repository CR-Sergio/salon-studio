import { useKeepAwake } from "expo-keep-awake";
import { useEffect, useMemo, useState } from "react";
import { AppState, BackHandler, ScrollView, Vibration, View } from "react-native";
import { store } from "../device";
import { type Arrival, arrivals, doorIsOpen, scan, showDate } from "../door/door.ts";
import type { State } from "../door/store.ts";
import { Arrivals } from "./Arrivals";
import { DoorHeader, Notice } from "./DoorHeader";
import { Button } from "./kit";
import { type Outcome, Result } from "./Result";
import { Scanner } from "./Scanner";
import { C } from "./theme.ts";

const SYNC_MS = 15_000;

export function DoorScreen({ state }: { state: State }) {
  useKeepAwake();
  const [tab, setTab] = useState<"SCAN" | "LIST">("SCAN");
  const [searching, setSearching] = useState(false);
  const [outcome, setOutcome] = useState<Outcome | null>(null);
  const door = state.door!;
  const list = useMemo(() => arrivals(door, state.queue), [door, state.queue]);

  useEffect(() => {
    const timer = setInterval(() => void store.sync(), SYNC_MS);
    const active = AppState.addEventListener("change", (s) => { if (s === "active") void store.sync(); });
    return () => { clearInterval(timer); active.remove(); };
  }, []);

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

  async function enter(guestId: string, people: number, method: "QR" | "MANUAL") {
    const r = await store.enter(guestId, people, method);
    show(r === "SAVED" ? { kind: "IN", guestId, people } : r === "FULL" ? { kind: "USED", guestId } : { kind: r });
    void store.sync();
  }

  function onCode(text: string) {
    const r = scan(door, list, text);
    if (r.kind === "INVALID") return show(r);
    const guestId = r.arrival.guest.id;
    if (r.kind === "USED") return show({ kind: "USED", guestId });
    if (!doorIsOpen(door, store.now())) return show({ kind: "CLOSED" });
    if (r.arrival.guest.party_size === 1) void enter(guestId, 1, "QR");
    else show({ kind: "ASK", guestId, method: "QR" });
  }

  const onManual = (a: Arrival) => (doorIsOpen(door, store.now()) ? show({ kind: "ASK", guestId: a.guest.id, method: "MANUAL" }) : show({ kind: "CLOSED" }));
  const toSearch = () => { setOutcome(null); setSearching(true); setTab("LIST"); };
  const early = door.event.status === "CONFIRMED" && !doorIsOpen(door, store.now());

  return (
    <View style={{ flex: 1, backgroundColor: C.bg }}>
      {tab === "SCAN" ? (
        <ScrollView contentContainerStyle={{ padding: 16, gap: 14 }}>
          <DoorHeader state={state} />
          {early && <Notice text={`El evento es el ${showDate(door.event.event_date)}. Puedes probar los pases, pero no se registran entradas hasta ese día.`} />}
          <Scanner list={list} paused={outcome !== null} onCode={onCode} onSearch={toSearch} />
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
      {outcome && <Result outcome={outcome} state={state} list={list} onEnter={enter} onSearch={toSearch} onNext={() => setOutcome(null)} />}
    </View>
  );
}
