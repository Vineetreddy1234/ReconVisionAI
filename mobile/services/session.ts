import * as SecureStore from "expo-secure-store";
import { Platform } from "react-native";

/**
 * The single owner of the access token.
 * Native: iOS Keychain / Android Keystore via expo-secure-store.
 * Expo web (development only): localStorage, as SecureStore has no web implementation.
 */
const TOKEN_KEY = "reconvision.accessToken";
const listeners = new Set<() => void>();
let token: string | null = null;

const storage = {
  async get(): Promise<string | null> {
    if (Platform.OS === "web") return globalThis.localStorage?.getItem(TOKEN_KEY) ?? null;
    return SecureStore.getItemAsync(TOKEN_KEY);
  },
  async set(value: string | null): Promise<void> {
    if (Platform.OS === "web") {
      if (value) globalThis.localStorage?.setItem(TOKEN_KEY, value);
      else globalThis.localStorage?.removeItem(TOKEN_KEY);
      return;
    }
    if (value) await SecureStore.setItemAsync(TOKEN_KEY, value);
    else await SecureStore.deleteItemAsync(TOKEN_KEY);
  },
};

async function write(value: string | null): Promise<void> {
  token = value;
  listeners.forEach((listener) => listener());
  try {
    await storage.set(value);
  } catch {
    // Persisting failed: the session still works until the app is closed.
  }
}

export const session = {
  /** Load the persisted token once at startup. */
  async restore(): Promise<string | null> {
    try {
      token = await storage.get();
    } catch {
      token = null;
    }
    return token;
  },
  getToken: (): string | null => token,
  setToken: (value: string): Promise<void> => write(value),
  clear: (): Promise<void> => (token === null ? Promise.resolve() : write(null)),
  subscribe(listener: () => void): () => void {
    listeners.add(listener);
    return () => {
      listeners.delete(listener);
    };
  },
};
