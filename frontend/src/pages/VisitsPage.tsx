import { CalendarPlus, Info } from 'lucide-react';
import { useEffect, useState } from 'react';
import { Link } from 'react-router';
import { Loading, Problem } from '@/components/Feedback';
import { useApp } from '@/context/AppContext';
import { api, codeOf } from '@/services/api';
import type { Appointment } from '@/types/appointment';
import { calendarLink, capital, clock, date } from '@/utils/format';

const COLOURS: Record<Appointment['status'], string> = {
  pending: 'bg-warning-100 text-warning-900',
  confirmed: 'bg-success-100 text-success-900',
  cancelled: 'bg-secondary-200 text-secondary-700',
  completed: 'bg-primary-100 text-primary-900',
};

export default function VisitsPage() {
  const { t, visitIds, setVisitIds } = useApp();
  const [visits, setVisits] = useState<Appointment[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  function load(signal?: AbortSignal) {
    setError(null);
    Promise.allSettled(visitIds.map((id) => api.visit(id, signal))).then((answers) => {
      if (signal?.aborted) return;
      const gone = visitIds.filter((_, index) => {
        const answer = answers[index];
        return answer.status === 'rejected' && codeOf(answer.reason) === 'not_found';
      });
      const failed = answers.find((answer) => answer.status === 'rejected');
      if (gone.length) setVisitIds((ids) => ids.filter((id) => !gone.includes(id)));
      else if (failed) setError(codeOf((failed as PromiseRejectedResult).reason));
      setVisits(answers.flatMap((answer) => (answer.status === 'fulfilled' ? [answer.value] : [])));
    });
  }

  useEffect(() => {
    const controller = new AbortController();
    load(controller.signal);
    return () => controller.abort();
  }, [visitIds]);

  const soonest = [...(visits ?? [])].sort((a, b) =>
    `${a.scheduledDate}${a.scheduledTime}`.localeCompare(`${b.scheduledDate}${b.scheduledTime}`),
  );

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="text-3xl font-bold">{t.visits.title}</h1>
        <p className="mt-2 text-secondary-600">{t.visits.lead}</p>
      </div>
      {error && <Problem code={error} onRetry={() => load()} />}
      {!visits && !error && <Loading />}
      {visits?.length === 0 && !error && (
        <div className="card p-10 text-center">
          <p className="mb-4">{t.visits.empty}</p>
          <Link to="/" className="link">
            {t.common.backToSearch}
          </Link>
        </div>
      )}
      {soonest.length > 0 && (
        <p className="flex gap-3 rounded-lg border border-primary-200 bg-primary-50 p-3 text-sm text-primary-900">
          <Info className="h-5 w-5 shrink-0" aria-hidden />
          {t.visits.notice}
        </p>
      )}
      {soonest.map((visit) => (
        <Visit
          key={visit.id}
          visit={visit}
          onChange={(changed) =>
            setVisits((old) => old!.map((item) => (item.id === changed.id ? changed : item)))
          }
          onRemove={() => setVisitIds((ids) => ids.filter((id) => id !== visit.id))}
        />
      ))}
    </div>
  );
}

interface VisitProps {
  visit: Appointment;
  onChange: (visit: Appointment) => void;
  onRemove: () => void;
}

function Visit({ visit, onChange, onRemove }: VisitProps) {
  const { t, language } = useApp();
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const over = visit.status === 'cancelled' || visit.status === 'completed';

  function cancel() {
    setAsking(false);
    setError(null);
    api.cancelVisit(visit.id).then(onChange, (failure) => setError(codeOf(failure)));
  }

  return (
    <article className="card space-y-3 p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <h2 className={`font-semibold ${visit.status === 'cancelled' ? 'line-through' : ''}`}>
          {capital(
            t.visits.when(
              date(visit.scheduledDate, language, 'weekday'),
              clock(visit.scheduledTime, language),
            ),
          )}
        </h2>
        <span className={`rounded-full px-2.5 py-1 text-xs font-medium ${COLOURS[visit.status]}`}>
          {t.visits.status[visit.status]}
        </span>
      </div>
      <p className="text-sm">
        <Link to={`/properties/${encodeURIComponent(visit.propertyId)}`} className="link">
          {visit.propertyAddress}
        </Link>
        <span className="mt-1 block text-secondary-600">{t.visit.zone(visit.timezone)}</span>
      </p>
      {error && <Problem code={error} />}
      <div className="flex flex-wrap gap-3">
        {over ? (
          <button type="button" onClick={onRemove} className="btn-secondary">
            {t.visits.remove}
          </button>
        ) : asking ? (
          <>
            <button type="button" onClick={cancel} className="btn bg-error-600 text-white hover:bg-error-700">
              {t.visits.sure}
            </button>
            <button type="button" onClick={() => setAsking(false)} className="btn-secondary">
              {t.visits.keep}
            </button>
          </>
        ) : (
          <>
            <a
              href={calendarLink(visit, t.visits.calendarTitle(visit.propertyAddress.split(',')[0]))}
              target="_blank"
              rel="noreferrer"
              className="btn-secondary"
            >
              <CalendarPlus className="h-4 w-4" aria-hidden />
              {t.visits.calendar}
            </a>
            <button type="button" onClick={() => setAsking(true)} className="btn-secondary">
              {t.visits.cancel}
            </button>
          </>
        )}
      </div>
    </article>
  );
}
