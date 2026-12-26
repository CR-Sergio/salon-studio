import { useState } from "react";
import { KeyboardAvoidingView, Platform, ScrollView, TextInput, View } from "react-native";
import { store } from "../device";
import { Button, S, T } from "./kit";
import { C } from "./theme.ts";

export function SignIn({ email: known, notice, onDone, onCancel }: { email?: string; notice?: string; onDone: () => void; onCancel?: () => void }) {
  const [email, setEmail] = useState(known ?? "");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function enter() {
    setBusy(true);
    setError("");
    const why = await store.signIn(email, password);
    setBusy(false);
    if (why) setError(why);
    else onDone();
  }

  return (
    <KeyboardAvoidingView behavior={Platform.OS === "ios" ? "padding" : undefined} style={{ flex: 1, backgroundColor: C.bg }}>
      <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={{ flexGrow: 1, justifyContent: "center", padding: 24, gap: 14 }}>
        <T display size={34} heading>Recepción</T>
        <T color={C.soft}>{known ? "Vuelve a entrar para mandar las entradas guardadas en este teléfono." : "Entra con tu cuenta del salón. Después de bajar la lista del evento, el escáner funciona sin internet."}</T>
        {!!notice && <View accessibilityRole="alert" style={{ backgroundColor: C.warnBg, borderRadius: 12, padding: 12 }}><T color={C.goldInk}>{notice}</T></View>}
        <View style={{ gap: 6 }}>
          <T bold size={14}>Correo</T>
          <TextInput accessibilityLabel="Correo" value={email} onChangeText={setEmail} autoCapitalize="none" autoComplete="email" keyboardType="email-address" inputMode="email" style={S.input} />
        </View>
        <View style={{ gap: 6 }}>
          <T bold size={14}>Contraseña</T>
          <TextInput accessibilityLabel="Contraseña" value={password} onChangeText={setPassword} secureTextEntry autoComplete="current-password" onSubmitEditing={enter} style={S.input} />
        </View>
        {!!error && <View accessibilityRole="alert" style={{ backgroundColor: C.badBg, borderRadius: 12, padding: 12 }}><T color={C.bad}>{error}</T></View>}
        <Button label={busy ? "Entrando…" : "Entrar"} icon="login" onPress={enter} disabled={busy || !email.trim() || !password} />
        {onCancel && <Button label="Seguir sin sincronizar" tone="outline" onPress={onCancel} />}
      </ScrollView>
    </KeyboardAvoidingView>
  );
}
