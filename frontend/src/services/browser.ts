/** What the browser remembers. Contact details are never saved here. */

type Storage = 'localStorage' | 'sessionStorage';

export function recall<T>(key: string, storage: Storage = 'localStorage'): T | null {
  try {
    return JSON.parse(window[storage].getItem(key) ?? 'null') as T | null;
  } catch {
    return null; // storage blocked, or changed by hand
  }
}

export function remember(key: string, value: unknown, storage: Storage = 'localStorage'): void {
  try {
    window[storage].setItem(key, JSON.stringify(value));
  } catch {
    // The page works the same, only without memory
  }
}
