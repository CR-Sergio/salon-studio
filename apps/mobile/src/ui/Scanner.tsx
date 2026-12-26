import { CameraView, useCameraPermissions } from "expo-camera";
import { type ReactNode, useRef, useState } from "react";
import { Linking, ScrollView, StyleSheet, View } from "react-native";
import { type Arrival, totals } from "../door/door.ts";
import { Button, Icon, people, S, T } from "./kit";
import { C } from "./theme.ts";

// D01 · escáner
export function Scanner({ children, list, paused, checking, onCode, onSearch }: { children: ReactNode; list: Arrival[]; paused: boolean; checking: boolean; onCode: (text: string) => void; onSearch: () => void }) {
  const [permission, ask] = useCameraPermissions();
  const [torch, setTorch] = useState(false);
  const [failed, setFailed] = useState("");
  const seen = useRef(false);
  if (!paused && seen.current) seen.current = false;
  const t = totals(list);
  const last = list.filter((a) => a.entries.length).sort((a, b) => Date.parse(b.entries.at(-1)!.entered_at) - Date.parse(a.entries.at(-1)!.entered_at))[0];

  return (
    <View style={{ flex: 1 }}>
      <ScrollView contentContainerStyle={{ flexGrow: 1, padding: 16, gap: 14 }}>
        {children}
        <View style={[S.panel, S.between]}>
          <View>
            <T bold size={13} color={C.soft}>LLEGADAS REGISTRADAS</T>
            <T testID="llegadas" bold size={30}>{t.entered} <T size={16} color={C.soft}>/ {t.expected} confirmados</T></T>
          </View>
          <T color={C.goldSoft} bold>{t.missing === 1 ? "Falta 1" : `Faltan ${t.missing}`}</T>
        </View>
        <View testID="visor" style={Q.frame}>
          {!permission ? <T color={C.soft}>Preparando la cámara…</T> : !permission.granted || failed ? (
            <View style={{ padding: 20, gap: 12 }}>
              <T center>{failed ? "No se pudo abrir la cámara. Busca al invitado por nombre." : "Para leer los pases, la app necesita usar la cámara."}</T>
              {!failed && <Button label="Permitir la cámara" icon="photo-camera" onPress={() => void (permission.canAskAgain ? ask() : Linking.openSettings())} />}
            </View>
          ) : (
            <>
              <CameraView style={StyleSheet.absoluteFill} facing="back" enableTorch={torch} barcodeScannerSettings={{ barcodeTypes: ["qr"] }} onMountError={(e) => setFailed(e.message)}
                onBarcodeScanned={paused ? undefined : ({ data }) => { if (!seen.current) { seen.current = true; onCode(data); } }} />
              <View pointerEvents="none" style={Q.guide} />
              <View pointerEvents="none" style={Q.hint}><Icon name="center-focus-strong" size={18} color={C.goldSoft} /><T bold size={14}>{checking ? "Revisando el pase…" : "Apunta al código QR del invitado"}</T></View>
            </>
          )}
        </View>
        {last && (
          <View style={[S.panel, S.row, { paddingVertical: 10 }]} testID="ultimo-acceso">
            <Icon name="check-circle-outline" size={20} color="#4ADE9A" />
            <T style={{ flexShrink: 1 }}>Último acceso: <T bold>{last.guest.name}</T> <T color={C.goldSoft}>({last.guest.table ? `Mesa ${last.guest.table}` : "sin mesa"} · {people(last.entries.at(-1)!.people)})</T></T>
          </View>
        )}
      </ScrollView>
      <View style={{ flexDirection: "row", gap: 10, paddingHorizontal: 16, paddingVertical: 10 }}>
        <Button label="Linterna" hint={torch ? "Encendida" : "Apagada"} icon={torch ? "flashlight-on" : "flashlight-off"} tone="dark" selected={torch} onPress={() => setTorch(!torch)} disabled={!permission?.granted} style={{ flex: 1 }} />
        <Button label="Buscar por nombre" icon="search" onPress={onSearch} style={{ flex: 1.3 }} />
      </View>
    </View>
  );
}

const Q = StyleSheet.create({
  frame: { flexGrow: 1, minHeight: 200, maxHeight: 320, borderRadius: 18, overflow: "hidden", backgroundColor: "#000000", borderWidth: 1, borderColor: C.line, alignItems: "center", justifyContent: "center" },
  guide: { height: "65%", maxHeight: 210, aspectRatio: 1, marginTop: 36, borderWidth: 4, borderColor: C.goldSoft, borderRadius: 24 },
  hint: { position: "absolute", top: 12, flexDirection: "row", gap: 8, alignItems: "center", backgroundColor: "rgba(0,0,0,0.75)", borderRadius: 20, paddingHorizontal: 14, paddingVertical: 8 },
});
