import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';
import { preferredLanguage, texts, type Language, type Texts } from '@/i18n';
import { api } from '@/services/api';
import { recall, remember } from '@/services/browser';
import type { ApiMode, Health } from '@/types/property';

interface AppContextValue {
  language: Language;
  setLanguage: (language: Language) => void;
  t: Texts;
  /** The only place that says where the listings come from. */
  mode: ApiMode;
  setMode: (mode: ApiMode) => void;
  health: Health | null;
  unreachable: boolean;
  checkHealth: () => void;
  /** Ids of the visits requested here. Whoever has an id can see and cancel the visit. */
  visitIds: string[];
  setVisitIds: (change: (ids: string[]) => string[]) => void;
}

const AppContext = createContext<AppContextValue | null>(null);

export function AppProvider({ children }: { children: ReactNode }) {
  const [language, changeLanguage] = useState<Language>(() => {
    const saved = recall<Language>('language');
    return saved && saved in texts ? saved : preferredLanguage();
  });
  const [chosenMode, chooseMode] = useState(() => recall<ApiMode>('mode'));
  const [health, setHealth] = useState<Health | null>(null);
  const [unreachable, setUnreachable] = useState(false);
  const [visitIds, changeVisitIds] = useState(() => recall<string[]>('visits') ?? []);

  const checkHealth = useCallback(() => {
    setUnreachable(false);
    api.health().then(setHealth, () => setUnreachable(true));
  }, []);
  useEffect(checkHealth, [checkHealth]);

  useEffect(() => {
    document.documentElement.lang = texts[language].locale;
    document.title = `${texts[language].title}: ${texts[language].tagline}`;
    remember('language', language);
  }, [language]);
  useEffect(() => remember('visits', visitIds), [visitIds]);

  const value = useMemo<AppContextValue>(() => {
    const usable = chosenMode && health?.modes[chosenMode]?.available;
    return {
      language,
      setLanguage: changeLanguage,
      t: texts[language],
      mode: usable ? chosenMode : (health?.defaultMode ?? 'mock'),
      setMode: (mode) => {
        remember('mode', mode);
        chooseMode(mode);
      },
      health,
      unreachable,
      checkHealth,
      visitIds,
      setVisitIds: changeVisitIds,
    };
  }, [language, chosenMode, health, unreachable, checkHealth, visitIds]);

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export function useApp(): AppContextValue {
  const context = useContext(AppContext);
  if (!context) throw new Error('useApp needs an AppProvider above it');
  return context;
}
