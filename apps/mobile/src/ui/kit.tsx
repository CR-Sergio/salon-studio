import MaterialIcons from "@expo/vector-icons/MaterialIcons";
import type { ComponentProps, ReactNode } from "react";
import { Pressable, type StyleProp, StyleSheet, Text, type TextStyle, View, type ViewStyle } from "react-native";
import { C, F, TOUCH } from "./theme.ts";

export type IconName = ComponentProps<typeof MaterialIcons>["name"];
export const Icon = ({ name, size = 22, color = C.text }: { name: IconName; size?: number; color?: string }) => <MaterialIcons name={name} size={size} color={color} aria-hidden />;

type TProps = { children: ReactNode; size?: number; color?: string; bold?: boolean; display?: boolean; center?: boolean; style?: StyleProp<TextStyle>; heading?: boolean; testID?: string; lines?: number };
export function T({ children, size = 15, color = C.text, bold, display, center, style, heading, testID, lines }: TProps) {
  return (
    <Text testID={testID} numberOfLines={lines} accessibilityRole={heading ? "header" : undefined} maxFontSizeMultiplier={1.4}
      style={[{ fontFamily: display ? F.display : bold ? F.bold : F.regular, fontSize: size, lineHeight: Math.round(size * 1.35), color }, center && { textAlign: "center" }, style]}>
      {children}
    </Text>
  );
}

const TONE = {
  gold: { bg: C.gold, fg: C.text, line: C.gold }, white: { bg: C.card, fg: C.ink, line: C.card }, dark: { bg: C.navy, fg: C.text, line: C.line },
  outline: { bg: "transparent", fg: C.text, line: C.soft }, light: { bg: C.card, fg: C.ink, line: C.outline },
} as const;
export function Button({ label, icon, onPress, tone = "gold", disabled, hint, style, name, selected }: {
  label: string; icon?: IconName; onPress: () => void; tone?: keyof typeof TONE; disabled?: boolean; hint?: string; style?: StyleProp<ViewStyle>; name?: string; selected?: boolean;
}) {
  const t = TONE[tone];
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={name ?? label} accessibilityState={{ disabled: !!disabled, selected }} disabled={disabled} onPress={onPress}
      style={({ pressed }) => [S.button, { backgroundColor: t.bg, borderColor: t.line, opacity: disabled ? 0.45 : pressed ? 0.8 : 1 }, style]}>
      {icon && <Icon name={icon} color={t.fg} />}
      <View style={{ flexShrink: 1 }}>
        <T bold size={16} color={t.fg} center={!hint}>{label}</T>
        {hint && <T size={13} color={t.fg}>{hint}</T>}
      </View>
    </Pressable>
  );
}

export const S = StyleSheet.create({
  button: { minHeight: TOUCH, borderRadius: 14, borderWidth: 1, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 10, paddingHorizontal: 16, paddingVertical: 8 },
  row: { flexDirection: "row", alignItems: "center", gap: 10 },
  between: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 10 },
  panel: { backgroundColor: C.panel, borderColor: C.line, borderWidth: 1, borderRadius: 14, padding: 14 },
  input: { minHeight: TOUCH, borderRadius: 12, borderWidth: 1, borderColor: C.outline, backgroundColor: C.card, color: C.ink, paddingHorizontal: 14, fontFamily: F.regular, fontSize: 16 },
});

/** Lo que el teléfono todavía no entrega: "2 entradas y 1 anulación". */
export const owed = (entries: number, voids: number) =>
  [entries && `${entries} ${entries === 1 ? "entrada" : "entradas"}`, voids && `${voids} ${voids === 1 ? "anulación" : "anulaciones"}`].filter(Boolean).join(" y ");
export const people = (n: number) => `${n} ${n === 1 ? "persona" : "personas"}`;
export const passes = (n: number) => `${n} ${n === 1 ? "pase" : "pases"}`;
