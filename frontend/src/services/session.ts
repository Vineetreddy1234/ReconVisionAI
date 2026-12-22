/**
 * The single owner of the access token.
 *
 * Stored in localStorage so a reload keeps you signed in. Any script on the page can read it, so
 * this is only appropriate because the app ships no third-party scripts. An httpOnly cookie is the
 * upgrade path if that changes.
 */
const TOKEN_KEY = "reconvision.accessToken";
const listeners = new Set<() => void>();

function read(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

let token = read();

function write(value: string | null): void {
  token = value;
  try {
    if (value) localStorage.setItem(TOKEN_KEY, value);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    // Storage unavailable (private mode): the session lasts until the tab closes.
  }
  listeners.forEach((listener) => listener());
}

export const session = {
  getToken: (): string | null => token,
  setToken: (value: string): void => write(value),
  clear: (): void => {
    if (token !== null) write(null);
  },
  subscribe(listener: () => void): () => void {
    listeners.add(listener);
    return () => listeners.delete(listener);
  },
};
