import { en, type Texts } from '@/texts/en';
import { es } from '@/texts/es';
import { pt } from '@/texts/pt';

export type { Texts };
export type Language = 'en' | 'pt' | 'es';

export const texts: Record<Language, Texts> = { en, pt, es };
export const languageNames: Record<Language, string> = {
  en: 'English',
  pt: 'Português',
  es: 'Español',
};

/** Return the first language of the browser that we speak. */
export function preferredLanguage(): Language {
  for (const tag of navigator.languages) {
    const base = tag.slice(0, 2).toLowerCase();
    if (base in texts) return base as Language;
  }
  return 'en';
}
