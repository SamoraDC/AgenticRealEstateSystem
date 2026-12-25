import { Home } from 'lucide-react';
import { Link, NavLink } from 'react-router';
import { useApp } from '@/context/AppContext';
import { languageNames, type Language } from '@/i18n';
import type { ApiMode } from '@/types/property';

const MODES: ApiMode[] = ['mock', 'real'];

export default function Header() {
  const { t, visitIds } = useApp();
  const page = ({ isActive }: { isActive: boolean }) =>
    `whitespace-nowrap rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
      isActive ? 'bg-primary-50 text-primary-700' : 'text-secondary-700 hover:bg-secondary-100'
    }`;

  return (
    <header className="border-b border-secondary-200 bg-white">
      <div className="page flex flex-wrap items-center gap-x-6 gap-y-3 py-3">
        <Link to="/" className="flex items-center gap-3 rounded-lg">
          <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-primary-600">
            <Home className="h-5 w-5 text-white" aria-hidden />
          </span>
          <span className="font-bold">{t.title}</span>
        </Link>
        <nav aria-label={t.nav.label} className="flex flex-1 gap-1">
          <NavLink to="/" end className={page}>
            {t.nav.search}
          </NavLink>
          <NavLink to="/appointments" className={page}>
            {t.nav.visits}
            {visitIds.length > 0 && ` (${visitIds.length})`}
          </NavLink>
        </nav>
        <div className="flex items-center gap-3">
          <ModeSwitch />
          <LanguageSelect />
        </div>
      </div>
      <SourceNotice />
    </header>
  );
}

function ModeSwitch() {
  const { t, mode, setMode, health } = useApp();
  return (
    <div role="group" aria-label={t.source.label} className="flex rounded-lg bg-secondary-100 p-1">
      {MODES.map((option) => {
        const available = health?.modes[option].available ?? option === 'mock';
        return (
          <button
            key={option}
            type="button"
            aria-pressed={mode === option}
            disabled={!available}
            title={available ? undefined : t.source.needsKey}
            onClick={() => setMode(option)}
            className={`rounded-md px-3 py-1.5 text-sm font-medium transition-colors disabled:cursor-not-allowed disabled:text-secondary-500 ${
              mode === option ? 'bg-white text-primary-700 shadow-sm' : 'text-secondary-700'
            }`}
          >
            {t.source[option]}
          </button>
        );
      })}
    </div>
  );
}

function LanguageSelect() {
  const { t, language, setLanguage } = useApp();
  return (
    <select
      aria-label={t.language}
      value={language}
      onChange={(event) => setLanguage(event.target.value as Language)}
      className="rounded-lg border border-secondary-300 bg-white px-2 py-2 text-sm"
    >
      {Object.entries(languageNames).map(([code, name]) => (
        <option key={code} value={code}>
          {name}
        </option>
      ))}
    </select>
  );
}

/** Nobody should mistake a fictitious listing for a real one. */
function SourceNotice() {
  const { t, mode, health } = useApp();
  if (!health) return null;
  const usage = health.modes.real.usage;
  return (
    <p
      className={`border-t py-1.5 text-xs ${
        mode === 'mock'
          ? 'border-warning-200 bg-warning-50 text-warning-900'
          : 'border-success-200 bg-success-50 text-success-900'
      }`}
    >
      <span className="page block">
        {mode === 'mock' ? t.source.mockNotice : t.source.realNotice}{' '}
        {mode === 'real' && usage && t.source.usage(usage.requests, usage.limit)}
      </span>
    </p>
  );
}
