import { PlayfairDisplay_700Bold } from "@expo-google-fonts/playfair-display/700Bold";
import { PlusJakartaSans_400Regular } from "@expo-google-fonts/plus-jakarta-sans/400Regular";
import { PlusJakartaSans_600SemiBold } from "@expo-google-fonts/plus-jakarta-sans/600SemiBold";
import { PlusJakartaSans_700Bold } from "@expo-google-fonts/plus-jakarta-sans/700Bold";
import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import { useFonts } from "expo-font";
import { StatusBar } from "expo-status-bar";
import { useEffect, useSyncExternalStore } from "react";
import { AppState, View } from "react-native";
import { SafeAreaProvider, SafeAreaView } from "react-native-safe-area-context";
import { store } from "./device";
import { DoorScreen } from "./ui/DoorScreen";
import { Events } from "./ui/Events";
import { Button, T } from "./ui/kit";
import { SignIn } from "./ui/SignIn";
import { C } from "./ui/theme.ts";

const SYNC_MS = 15_000;

// Recepción (SRS §6 Fase 4; Operativo §2.5; mockups D01-D03): entrar → elegir evento y puerta → escanear.
export default function App() {
  const state = useSyncExternalStore(store.subscribe, store.getState, store.getState);
  const [fonts] = useFonts({ PlusJakartaSans_400Regular, PlusJakartaSans_600SemiBold, PlusJakartaSans_700Bold, PlayfairDisplay_700Bold, ...MaterialIcons.font });
  useEffect(() => {
    void store.start().then(() => store.sync());
    const timer = setInterval(() => void store.sync(), SYNC_MS);
    const active = AppState.addEventListener("change", (s) => { if (s === "active") void store.sync(); });
    return () => { clearInterval(timer); active.remove(); };
  }, []);
  if (!state.ready || !fonts) return <View style={{ flex: 1, backgroundColor: C.bg }} />;
  return (
    <SafeAreaProvider>
      <StatusBar style="light" />
      <SafeAreaView style={{ flex: 1, backgroundColor: C.bg }}>
        {!!state.damaged && (
          <View accessibilityRole="alert" style={{ backgroundColor: C.warnBg, padding: 14, gap: 10 }}>
            <T color={C.goldInk}>{state.damaged}</T>
            <Button label="Entendido" tone="light" onPress={store.dismissDamaged} />
          </View>
        )}
        {state.door ? <DoorScreen state={state} /> : state.user ? <Events state={state} /> : <SignIn notice={state.closedWhy} onDone={() => void store.sync()} />}
      </SafeAreaView>
    </SafeAreaProvider>
  );
}
