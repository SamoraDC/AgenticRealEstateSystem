import labels from '../../../app/texts/labels.json';
import { texts, type Language } from '@/i18n';
import type { Appointment } from '@/types/appointment';
import type { Property } from '@/types/property';

/** Name a code with the same words that the agents use. An unknown code is shown as it came. */
export function label(group: keyof typeof labels, code: string, language: Language): string {
  const table = labels[group] as Record<string, Record<Language, string>>;
  return table[code]?.[language] ?? code.replace(/_/g, ' ');
}

export function capital(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export const propertyTypes = Object.keys(labels.types);
export const amenityCodes = Object.keys(labels.amenities);

function number(value: number, language: Language): string {
  return new Intl.NumberFormat(texts[language].locale, {
    maximumFractionDigits: 0,
    useGrouping: true,
  }).format(value);
}

export function money(value: number, language: Language): string {
  return `${language === 'en' ? '$' : 'US$ '}${number(value, language)}`;
}

/** Square feet, after square metres for whoever thinks in metres. */
export function area(feet: number, language: Language): string {
  const original = `${number(feet, language)} sq ft`;
  return language === 'en'
    ? original
    : `${number(feet * 0.092903, language)} m² (${original})`;
}

/** Write "2026-12-29" as a date. It is a calendar day, so no time zone may move it. */
export function date(day: string, language: Language, style: 'weekday' | 'year'): string {
  return new Intl.DateTimeFormat(texts[language].locale, {
    day: 'numeric',
    month: 'long',
    ...(style === 'weekday' ? { weekday: 'long' } : { year: 'numeric' }),
    timeZone: 'UTC',
  }).format(new Date(`${day}T00:00:00Z`));
}

export function clock(at: string, language: Language): string {
  return new Intl.DateTimeFormat(texts[language].locale, {
    hour: 'numeric',
    minute: '2-digit',
    timeZone: 'UTC',
  }).format(new Date(`1970-01-01T${at.slice(0, 5)}:00Z`));
}

/** The address without the street, which is shown apart. */
export function place(listing: Property): string {
  return [listing.city, [listing.state, listing.zipCode].filter(Boolean).join(' ')].join(', ');
}

/** The numbers that let someone choose between listings. Gaps are left out. */
export function summary(listing: Property, language: Language): string[] {
  const { listing: t } = texts[language];
  return [
    listing.bedrooms !== null && t.bedrooms(listing.bedrooms),
    listing.bathrooms !== null && t.bathrooms(listing.bathrooms),
    listing.squareFootage !== null && area(listing.squareFootage, language),
  ].filter((part): part is string => Boolean(part));
}

/** Open Google Calendar with the event filled in. Nothing is sent until the person saves it. */
export function calendarLink(visit: Appointment, title: string): string {
  const start = new Date(`${visit.scheduledDate}T${visit.scheduledTime}:00Z`);
  const end = new Date(start.getTime() + visit.durationMinutes * 60_000);
  const compact = (moment: Date) => moment.toISOString().slice(0, 19).replace(/[-:]/g, '');
  const query = new URLSearchParams({
    action: 'TEMPLATE',
    text: title,
    dates: `${compact(start)}/${compact(end)}`,
    ctz: visit.timezone,
    location: visit.propertyAddress,
  });
  return `https://calendar.google.com/calendar/render?${query}`;
}
