import labels from '../../../app/texts/labels.json';
import { t } from '@/texts';
import type { Appointment } from '@/types/appointment';
import type { Property } from '@/types/property';

/** Always the same, because the browser would write dates and numbers in its own language. */
const LOCALE = 'en-US';

/** Name a code with the same words that the agents use. An unknown code is shown as it came. */
export function label(group: keyof typeof labels, code: string): string {
  const table: Record<string, string> = labels[group];
  return table[code] ?? code.replace(/_/g, ' ');
}

export function capital(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export const propertyTypes = Object.keys(labels.types);
export const amenityCodes = Object.keys(labels.amenities);

const whole = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 0 });

export function money(value: number): string {
  return `$${whole.format(value)}`;
}

export function area(feet: number): string {
  return `${whole.format(feet)} sq ft`;
}

/** Write "2026-12-29" as a date. It is a calendar day, so no time zone may move it. */
export function date(day: string, style: 'weekday' | 'year'): string {
  return new Intl.DateTimeFormat(LOCALE, {
    day: 'numeric',
    month: 'long',
    ...(style === 'weekday' ? { weekday: 'long' } : { year: 'numeric' }),
    timeZone: 'UTC',
  }).format(new Date(`${day}T00:00:00Z`));
}

export function clock(at: string): string {
  return new Intl.DateTimeFormat(LOCALE, {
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
export function summary(listing: Property): string[] {
  return [
    listing.bedrooms !== null && t.listing.bedrooms(listing.bedrooms),
    listing.bathrooms !== null && t.listing.bathrooms(listing.bathrooms),
    listing.squareFootage !== null && area(listing.squareFootage),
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
