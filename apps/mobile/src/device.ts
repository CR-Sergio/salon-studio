// Puente con el teléfono: almacenamiento, llavero, red y reloj para `door/store.ts`.
import AsyncStorage from "@react-native-async-storage/async-storage";
import { randomUUID } from "expo-crypto";
import * as SecureStore from "expo-secure-store";
import { Platform } from "react-native";
import { createStore, type Ports, type Storage } from "./door/store.ts";

if (!__DEV__ && !process.env.EXPO_PUBLIC_API_URL) throw new Error("Falta EXPO_PUBLIC_API_URL: la app instalada no sabría a qué servidor llamar");
const API_URL = (process.env.EXPO_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/+$/, "");
const TIMEOUT_MS = 12_000; // en la puerta, una red lenta cuenta como sin red

const storage: Storage = {
  get: (k) => AsyncStorage.getItem(k),
  set: (pairs) => AsyncStorage.multiSet(pairs),
  remove: (keys) => AsyncStorage.multiRemove(keys),
  keys: async () => [...(await AsyncStorage.getAllKeys())],
};

// El navegador no tiene llavero: la versión web solo se usa en las pruebas y guarda la sesión en memoria de la pestaña
const memory = new Map<string, string>();
const secret: Ports["secret"] = Platform.OS === "web"
  ? { get: async (k) => memory.get(k) ?? null, set: async (k, v) => void memory.set(k, v), remove: async (k) => void memory.delete(k) }
  : { get: (k) => SecureStore.getItemAsync(k), set: (k, v) => SecureStore.setItemAsync(k, v), remove: (k) => SecureStore.deleteItemAsync(k) };

const request: Ports["request"] = async (method, path, token, body) => {
  const abort = new AbortController();
  const timer = setTimeout(() => abort.abort(), TIMEOUT_MS);
  try {
    const res = await fetch(`${API_URL}/api/v1${path}`, {
      method, signal: abort.signal, credentials: "omit",
      headers: { "X-Client-Type": "native", ...(body ? { "Content-Type": "application/json" } : {}), ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      ...(body ? { body: JSON.stringify(body) } : {}),
    });
    // un 200 que no se puede leer (señal cortada a medias, página de un WiFi) cuenta como sin red
    return { status: res.status, body: await res.json().catch((e: unknown) => { if (res.ok) throw e; return null; }) };
  } catch {
    return { status: 0, body: null };
  } finally {
    clearTimeout(timer);
  }
};

export const store = createStore({ storage, secret, request, uuid: randomUUID, now: Date.now });
