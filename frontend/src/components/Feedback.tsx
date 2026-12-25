import { AlertCircle, Loader2 } from 'lucide-react';
import { Component, type ReactNode } from 'react';
import { useApp } from '@/context/AppContext';

export function Loading() {
  const { t } = useApp();
  return (
    <p role="status" className="flex items-center justify-center gap-3 py-16 text-secondary-600">
      <Loader2 className="h-5 w-5 animate-spin" aria-hidden />
      {t.common.loading}
    </p>
  );
}

/** Keeps a page that breaks while drawing from erasing the rest of the application. */
export class Boundary extends Component<{ children: ReactNode }, { broken: boolean }> {
  state = { broken: false };

  static getDerivedStateFromError() {
    return { broken: true };
  }

  render() {
    if (!this.state.broken) return this.props.children;
    return <Problem code="internal" onRetry={() => this.setState({ broken: false })} />;
  }
}

/** A failure in the language of the page, and a way out of it. */
export function Problem({ code, onRetry }: { code: string; onRetry?: () => void }) {
  const { t } = useApp();
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center gap-3 rounded-lg border border-error-200 bg-error-50 p-3 text-sm text-error-800"
    >
      <AlertCircle className="h-5 w-5 shrink-0" aria-hidden />
      <span className="flex-1">{t.errors[code] ?? t.errors.internal}</span>
      {onRetry && (
        <button type="button" onClick={onRetry} className="font-medium underline">
          {t.common.retry}
        </button>
      )}
    </div>
  );
}
