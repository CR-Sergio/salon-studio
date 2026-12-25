import { useMemo, useState } from "react";
import { FlatList, Pressable, ScrollView, TextInput, View } from "react-native";
import { type Arrival, type Filter, filterPeople, search, timeIn, totals } from "../door/door.ts";
import type { State } from "../door/store.ts";
import { Button, Icon, S, T } from "./kit";
import { C } from "./theme.ts";
import { VoidButton } from "./VoidButton";

const FILTERS: [Filter, string][] = [["ALL", "Todos"], ["ARRIVED", "Llegaron"], ["MISSING", "Por llegar"], ["UNCONFIRMED", "Sin confirmar"]];

// D03 · lista de llegadas
export function Arrivals({ state, list, autoFocus, onManual }: { state: State; list: Arrival[]; autoFocus: boolean; onManual: (a: Arrival) => void }) {
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState<Filter>("ALL");
  const t = totals(list);
  const counts = filterPeople(list);
  const shown = useMemo(() => search(list, q, filter), [list, q, filter]);
  const zone = state.door!.timezone;
  return (
    <FlatList data={shown} keyExtractor={(a) => a.guest.id} keyboardShouldPersistTaps="handled" style={{ backgroundColor: C.paper }} contentContainerStyle={{ padding: 16, gap: 12 }}
      ListHeaderComponent={
        <View style={{ gap: 14 }}>
          {/* Al buscar, el primer resultado tiene que caber sobre el teclado. Un filtro puesto no se esconde. */}
          {!q && <T display size={28} color={C.ink} heading>Lista de llegadas</T>}
          <View>
            <TextInput accessibilityLabel="Buscar por nombre, grupo o mesa" placeholder="Buscar por nombre, grupo o mesa" placeholderTextColor={C.muted} value={q} onChangeText={setQ} autoFocus={autoFocus} autoCorrect={false}
              style={[S.input, { paddingRight: 56 }]} />
            {!!q && <Pressable accessibilityRole="button" accessibilityLabel="Borrar la búsqueda" onPress={() => setQ("")} style={{ position: "absolute", right: 0, width: 52, height: 52, alignItems: "center", justifyContent: "center" }}><Icon name="cancel" color={C.muted} /></Pressable>}
          </View>
          {!q && <View style={{ flexDirection: "row", backgroundColor: C.card, borderColor: C.outline, borderWidth: 1, borderRadius: 14, paddingVertical: 12 }}>
            {([["Llegaron", t.entered, C.ok], ["Por llegar", t.missing, C.gold], ["Sin confirmar", t.unconfirmed, C.bad]] as const).map(([label, n, color]) => (
              <View key={label} style={{ flex: 1, alignItems: "center" }}><T bold size={13} color={color} center>{label}</T><T testID={`total-${label}`} bold size={26} color={C.ink}>{n}</T><T size={12} color={C.muted}>personas</T></View>
            ))}
          </View>}
          {(!q || filter !== "ALL") && <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 8 }}>
            {FILTERS.map(([f, label]) => (
              <Button key={f} label={`${label} ${counts[f]}`} selected={filter === f} tone={filter === f ? "dark" : "light"} onPress={() => setFilter(f)} />
            ))}
          </ScrollView>}
        </View>
      }
      ListEmptyComponent={<T color={C.muted}>{list.length ? "Nadie coincide con la búsqueda." : "Este evento todavía no tiene invitados."}</T>}
      renderItem={({ item }) => <Row a={item} zone={zone} onManual={onManual} />} />
  );
}

function Row({ a, zone, onManual }: { a: Arrival; zone: string; onManual: (a: Arrival) => void }) {
  const { guest, entered, remaining, entries, pending } = a;
  const last = entries.at(-1);
  const over = entered > guest.party_size;
  const unconfirmed = guest.rsvp_status !== "CONFIRMED";
  const [tag, bg, fg] = over ? ["Entraron de más", C.badBg, C.bad] as const : entered && !remaining ? ["Llegó", C.okBg, C.ok] as const : entered ? ["Llegaron algunos", C.okBg, C.ok] as const
    : unconfirmed ? [guest.rsvp_status === "DECLINED" ? "No asiste" : "Sin confirmar", C.badBg, C.bad] as const : ["Por llegar", C.warnBg, C.goldInk] as const;
  return (
    <View testID="fila" style={{ backgroundColor: C.card, borderRadius: 14, borderWidth: 1, borderColor: C.outline, borderLeftWidth: 6, borderLeftColor: over || (unconfirmed && !entered) ? C.bad : entered ? C.ok : C.goldSoft, padding: 14, gap: 10 }}>
      <View style={[S.between, { alignItems: "flex-start" }]}>
        <View style={{ flexShrink: 1, gap: 4 }}>
          <View style={{ alignSelf: "flex-start", backgroundColor: bg, borderRadius: 8, paddingHorizontal: 8, paddingVertical: 2 }}><T bold size={13} color={fg}>{tag}</T></View>
          <T bold size={17} color={C.ink}>{guest.name}</T>
          <T size={14} color={C.muted}>{[guest.group, `${entered} de ${guest.party_size}`].filter(Boolean).join(" · ")}</T>
          {!!guest.menu && <T size={14} color={C.muted}>{guest.menu}</T>}
          {guest.allergies && <T bold size={14} color={C.bad}>Alergia: {guest.allergies}</T>}
          {guest.needs_high_chair && <T size={14} color={C.goldInk}>Silla para bebé</T>}
        </View>
        <View style={{ backgroundColor: C.low, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 6, alignItems: "center" }}><T bold size={12} color={C.muted}>MESA</T><T bold size={24} color={C.ink}>{guest.table ?? "—"}</T></View>
      </View>
      {last && <T size={14} color={C.ok}>Última entrada {timeIn(zone, last.entered_at)} · {last.gate} · {last.method === "QR" ? "QR" : "manual"}{pending ? " · por sincronizar" : ""}</T>}
      {remaining > 0 && <Button label="Registrar entrada manual" name={`Registrar entrada manual de ${guest.name}`} icon="how-to-reg" onPress={() => onManual(a)} />}
      {last && <VoidButton key={last.id} guest={guest} entry={last} zone={zone} label="Anular última entrada" tone="light" />}
    </View>
  );
}
