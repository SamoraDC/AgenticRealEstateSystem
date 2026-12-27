import { MessageCircle } from 'lucide-react';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useSearchParams } from 'react-router';
import { Loading, Problem } from '@/components/Feedback';
import PropertyCard from '@/components/PropertyCard';
import SearchForm from '@/components/SearchForm';
import { useApp } from '@/context/AppContext';
import { useChat } from '@/context/ChatContext';
import { api, codeOf } from '@/services/api';
import { t } from '@/texts';
import type { PropertyPage, SearchFilters, SortOrder } from '@/types/property';

const PAGE = 24;
const ORDERS: SortOrder[] = ['cheapest', 'largest', 'newest'];
const TEXT_FILTERS = [
  'city',
  'state',
  'minPrice',
  'maxPrice',
  'minBedrooms',
  'minBathrooms',
  'minSquareFootage',
  'maxSquareFootage',
  'propertyType',
  'pets',
] as const;

/** Read only the filters we know, because the API refuses any other. */
function readFilters(params: URLSearchParams): SearchFilters {
  const filters: SearchFilters = {};
  for (const name of TEXT_FILTERS) {
    const value = params.get(name);
    if (value) filters[name] = value;
  }
  const amenities = params.getAll('amenities');
  if (amenities.length) filters.amenities = amenities;
  return filters;
}

export default function HomePage() {
  const { mode, checkHealth } = useApp();
  const chat = useChat();
  const [params, setParams] = useSearchParams();
  const filters = useMemo(() => readFilters(params), [params]);
  const order = ORDERS.find((known) => known === params.get('order')) ?? 'cheapest';

  const [page, setPage] = useState<PropertyPage | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const pending = useRef<AbortController>();

  // A live search spends quota, so it waits until someone asks for it
  const waiting = mode === 'real' && Object.keys(filters).length === 0;

  const load = useCallback(
    async (offset: number) => {
      pending.current?.abort();
      const controller = new AbortController();
      pending.current = controller;
      setLoading(true);
      setError(null);
      try {
        const query = { ...filters, order, offset, limit: PAGE };
        const next = await api.search(mode, query, controller.signal);
        setPage((old) =>
          old && offset ? { ...next, items: [...old.items, ...next.items] } : next,
        );
        if (mode === 'real') checkHealth(); // the search may have used the monthly plan
      } catch (failure) {
        if (!controller.signal.aborted) setError(codeOf(failure));
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    },
    [filters, order, mode, checkHealth],
  );

  useEffect(() => {
    setPage(null);
    if (!waiting) void load(0);
    return () => pending.current?.abort();
  }, [load, waiting]);

  function search(chosen: URLSearchParams) {
    if (order !== 'cheapest') chosen.set('order', order);
    setParams(chosen);
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold">{t.home.title}</h1>
          <p className="mt-2 text-secondary-600">{t.home.lead}</p>
        </div>
        <button type="button" onClick={chat.open} className="btn-primary">
          <MessageCircle className="h-4 w-4" aria-hidden />
          {t.home.talk}
        </button>
      </div>

      <SearchForm key={params.toString()} filters={filters} onSearch={search} />

      {waiting && <Hint title={t.results.chooseCity} text={t.results.chooseCityHint} />}
      {error && <Problem code={error} onRetry={() => void load(page?.items.length ?? 0)} />}
      {page && page.total === 0 && (
        <Hint title={t.results.none} text={t.results.noneHint}>
          <button type="button" onClick={chat.open} className="btn-secondary mt-4">
            {t.home.talk}
          </button>
        </Hint>
      )}
      {page && page.total > 0 && (
        <section aria-label={t.nav.search} className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p role="status" className="text-sm text-secondary-700">
              {t.results.count(page.items.length, page.total)}
            </p>
            <label className="flex items-center gap-2 text-sm">
              {t.results.order}
              <select
                value={order}
                onChange={(event) => {
                  const chosen = new URLSearchParams(params);
                  chosen.set('order', event.target.value);
                  setParams(chosen, { replace: true });
                }}
                className="field w-auto"
              >
                {ORDERS.map((option) => (
                  <option key={option} value={option}>
                    {t.results[option]}
                  </option>
                ))}
              </select>
            </label>
          </div>
          {page.notChecked.length > 0 && (
            <p className="rounded-lg border border-warning-200 bg-warning-50 p-3 text-sm text-warning-900">
              {t.results.notChecked(
                page.notChecked.map((name) => t.results.unchecked[name]).join(` ${t.common.and} `),
              )}
            </p>
          )}
          <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
            {page.items.map((listing) => (
              <PropertyCard key={listing.id} listing={listing} />
            ))}
          </div>
          {page.items.length < page.total && (
            <div className="text-center">
              <button
                type="button"
                disabled={loading}
                onClick={() => void load(page.items.length)}
                className="btn-secondary px-6"
              >
                {loading ? t.common.loading : t.results.more}
              </button>
            </div>
          )}
        </section>
      )}
      {loading && !page && <Loading />}
    </div>
  );
}

function Hint({ title, text, children }: { title: string; text: string; children?: React.ReactNode }) {
  return (
    <div className="card p-10 text-center">
      <h2 className="text-lg font-semibold">{title}</h2>
      <p className="mx-auto mt-2 max-w-xl text-secondary-600">{text}</p>
      {children}
    </div>
  );
}
