// This tab's recent questions (sessionStorage only: never sent anywhere, gone when the tab
// closes). The Search page adds to it; the sidebar lists it.

const KEY = "recent-searches";
const EVENT = "recent-searches-change";
const MAX = 8;
const EMPTY: string[] = [];
let cachedRaw: string | null = null;
let cachedList: string[] = EMPTY;

export function readRecentSearches(): string[] {
  const raw = sessionStorage.getItem(KEY);
  if (raw !== cachedRaw) {
    // useSyncExternalStore needs a stable reference until the data really changes.
    cachedRaw = raw;
    try {
      const parsed: unknown = raw ? JSON.parse(raw) : [];
      cachedList = Array.isArray(parsed) ? parsed.filter((q) => typeof q === "string") : EMPTY;
    } catch {
      cachedList = EMPTY;
    }
  }
  return cachedList;
}

export function addRecentSearch(question: string) {
  const next = [question, ...readRecentSearches().filter((q) => q !== question)].slice(0, MAX);
  sessionStorage.setItem(KEY, JSON.stringify(next));
  window.dispatchEvent(new Event(EVENT));
}

export function subscribeRecentSearches(callback: () => void) {
  window.addEventListener(EVENT, callback);
  return () => window.removeEventListener(EVENT, callback);
}
