import { useEffect, useState, type FormEvent } from 'react';
import { Problem } from '@/components/Feedback';
import { useApp } from '@/context/AppContext';
import { api, codeOf } from '@/services/api';
import type { DaySlots } from '@/types/appointment';
import type { VisitDraft } from '@/types/agent';
import type { Property } from '@/types/property';
import { capital, clock, date } from '@/utils/format';

interface Props {
  listing: Property;
  /** The day and the hour that the customer chose in the conversation. */
  draft: VisitDraft | null;
  sessionId: string;
  onSent: () => void;
  onClose: () => void;
}

/** The agents fill in the day and the hour. Only a person can send the request. */
export default function VisitForm({ listing, draft, sessionId, onSent, onClose }: Props) {
  const { t, language, mode, setVisitIds } = useApp();
  const v = t.visit;
  const [day, setDay] = useState(draft?.day ?? new Date().toISOString().slice(0, 10));
  const [at, setAt] = useState(draft?.at.slice(0, 5) ?? '');
  const [calendar, setCalendar] = useState<DaySlots | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const [attempt, setAttempt] = useState(0); // a refused request reads the calendar again

  useEffect(() => {
    if (!day) return;
    const controller = new AbortController();
    api.slots(mode, listing.id, day, controller.signal).then(
      (answer) => {
        setCalendar(answer);
        setAt((old) => (answer.slots.some((slot) => slot.available && slot.time === old) ? old : ''));
      },
      (failure) => {
        if (!controller.signal.aborted) setError(codeOf(failure));
      },
    );
    return () => controller.abort();
  }, [mode, listing.id, day, attempt]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const answers = new FormData(event.currentTarget);
    const text = (name: string) => String(answers.get(name) ?? '').trim();
    setSending(true);
    setError(null);
    try {
      const visit = await api.requestVisit(mode, {
        propertyId: listing.id,
        clientName: text('name'),
        clientEmail: text('email'),
        clientPhone: text('phone'),
        preferredDate: day,
        preferredTime: at,
        message: text('message') || undefined,
        sessionId,
      });
      setVisitIds((ids) => [visit.id, ...ids]);
      onSent();
    } catch (failure) {
      setError(codeOf(failure));
      setAttempt((count) => count + 1);
      setSending(false);
    }
  }

  const free = calendar?.slots.filter((slot) => slot.available) ?? [];
  const closed = calendar?.closedCode;

  return (
    <form onSubmit={submit} className="space-y-3 rounded-lg border border-primary-200 bg-primary-50 p-4 text-sm">
      <div>
        <h3 className="font-semibold">{v.title}</h3>
        <p className="text-secondary-600">{listing.addressLine1}</p>
      </div>
      <label className="block">
        <span className="label">{v.day}</span>
        <input
          type="date"
          required
          value={day}
          onChange={(event) => setDay(event.target.value)}
          className="field"
        />
      </label>
      {calendar && (
        <fieldset>
          <legend className="label">{v.hour}</legend>
          {free.length > 0 ? (
            <div className="flex flex-wrap gap-2">
              {free.map((slot) => (
                <label key={slot.id}>
                  <input
                    type="radio"
                    name="hour"
                    required
                    checked={at === slot.time}
                    onChange={() => setAt(slot.time)}
                    className="peer sr-only"
                  />
                  <span className="block cursor-pointer rounded-lg border border-secondary-300 bg-white px-3 py-1.5 peer-checked:border-primary-600 peer-checked:bg-primary-600 peer-checked:text-white peer-focus-visible:ring-2 peer-focus-visible:ring-primary-500 peer-focus-visible:ring-offset-2">
                    {clock(slot.time, language)}
                  </span>
                </label>
              ))}
            </div>
          ) : (
            <p>{closed ? t.errors[closed] : v.noHours}</p>
          )}
          <p className="mt-2 text-xs text-secondary-600">{v.zone(calendar.timezone)}</p>
        </fieldset>
      )}
      {calendar && free.length === 0 && calendar.nextOpenDays.length > 0 && (
        <div>
          <span className="label">{v.nextDays}</span>
          <div className="flex flex-wrap gap-2">
            {calendar.nextOpenDays.slice(0, 3).map((open) => (
              <button key={open} type="button" onClick={() => setDay(open)} className="btn-secondary px-3 py-1.5">
                {capital(date(open, language, 'weekday'))}
              </button>
            ))}
          </div>
        </div>
      )}
      <label className="block">
        <span className="label">{v.name}</span>
        <input name="name" required minLength={2} maxLength={120} autoComplete="name" className="field" />
      </label>
      <label className="block">
        <span className="label">{v.email}</span>
        <input name="email" type="email" required maxLength={254} autoComplete="email" className="field" />
      </label>
      <label className="block">
        <span className="label">{v.phone}</span>
        <input
          name="phone"
          type="tel"
          required
          minLength={7}
          maxLength={40}
          autoComplete="tel"
          placeholder="+1 305 555 0100"
          className="field"
        />
      </label>
      <label className="block">
        <span className="label">{v.message}</span>
        <textarea name="message" rows={2} maxLength={1000} className="field" />
      </label>
      <p className="text-xs text-secondary-600">{v.privacy}</p>
      {error && <Problem code={error} />}
      <div className="flex gap-2">
        <button type="submit" disabled={sending || !at} className="btn-primary flex-1">
          {sending ? v.sending : v.send}
        </button>
        <button type="button" onClick={onClose} className="btn-secondary">
          {v.notNow}
        </button>
      </div>
    </form>
  );
}
