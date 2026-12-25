import { ArrowRight, Loader2, MessageCircle, RotateCcw, Send, X } from 'lucide-react';
import { useEffect, useRef, useState, type KeyboardEvent } from 'react';
import { Link } from 'react-router';
import { Problem } from '@/components/Feedback';
import { Rent } from '@/components/PropertyCard';
import VisitForm from '@/components/VisitForm';
import { useApp } from '@/context/AppContext';
import { useChat, type Line } from '@/context/ChatContext';
import type { ResultCard } from '@/types/agent';
import { summary } from '@/utils/format';

export default function PropertyAgentChat() {
  const { t } = useApp();
  const { isOpen, open } = useChat();
  if (isOpen) return <Panel />;
  return (
    <button
      type="button"
      onClick={open}
      className="btn-primary fixed bottom-6 right-6 z-40 rounded-full p-4 shadow-strong sm:px-5 sm:py-3"
    >
      <MessageCircle className="h-5 w-5" aria-hidden />
      <span className="sr-only sm:not-sr-only">{t.chat.open}</span>
    </button>
  );
}

function Panel() {
  const { t } = useApp();
  const chat = useChat();
  const { current, lines, busy, failure } = chat;
  const agent = current?.agentName ?? 'Alex';
  const log = useRef<HTMLDivElement>(null);

  // The form opens by itself when an agent prepares a visit, and also by hand
  const [formOpen, setFormOpen] = useState(false);
  const draft = current?.visitDraft ?? null;
  const listing = agent === 'Mike' ? current?.selected : null;
  useEffect(() => setFormOpen(Boolean(draft)), [draft]);

  // Show the last line from its beginning, without moving the page behind the panel
  useEffect(() => {
    const last = log.current?.querySelector<HTMLElement>('[data-line]:last-of-type');
    if (log.current && last) log.current.scrollTop = last.offsetTop - log.current.offsetTop - 16;
  }, [lines, busy, failure, formOpen]);

  return (
    <section
      role="dialog"
      aria-label={t.chat.open}
      onKeyDown={(event) => event.key === 'Escape' && chat.close()}
      className="fixed inset-0 z-40 flex flex-col bg-white shadow-strong sm:inset-auto sm:bottom-6 sm:right-6 sm:h-[min(44rem,calc(100vh-3rem))] sm:w-[26rem] sm:rounded-xl sm:border sm:border-secondary-200"
    >
      <header className="flex items-center gap-3 border-b border-secondary-200 px-4 py-3">
        <Avatar name={agent} />
        <div className="flex-1">
          <h2 className="font-semibold">{agent}</h2>
          <p className="text-xs text-secondary-600">{t.chat.roles[agent]}</p>
        </div>
        <IconButton text={t.chat.restart} onClick={chat.restart} disabled={busy}>
          <RotateCcw className="h-4 w-4" aria-hidden />
        </IconButton>
        <IconButton text={t.common.close} onClick={chat.close}>
          <X className="h-5 w-5" aria-hidden />
        </IconButton>
      </header>

      <div ref={log} role="log" className="flex-1 space-y-4 overflow-y-auto p-4">
        {chat.expired && <Aside text={t.chat.expired} />}
        {lines.map((line) => (
          <article key={line.id} data-line>
            <Turn line={line} />
          </article>
        ))}
        {busy && (
          <p className="flex items-center gap-2 text-sm text-secondary-600">
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
            {t.chat.typing}
          </p>
        )}
        {failure && <Problem code={failure.code} onRetry={failure.retry} />}
        {!busy && listing && current && formOpen && (
          <VisitForm
            key={`${listing.id} ${draft?.day} ${draft?.at}`}
            listing={listing}
            draft={draft}
            sessionId={current.sessionId}
            onSent={() => {
              setFormOpen(false);
              chat.visitSent();
            }}
            onClose={() => setFormOpen(false)}
          />
        )}
        {!busy && !failure && !formOpen && (
          <div className="flex flex-wrap gap-2">
            {listing && (
              <Chip text={t.chat.openForm} onClick={() => setFormOpen(true)} strong />
            )}
            {current?.suggestions.map((text) => (
              <Chip key={text} text={text} onClick={() => chat.send(text)} />
            ))}
          </div>
        )}
      </div>

      <Composer />
    </section>
  );
}

function Turn({ line }: { line: Line }) {
  const { t } = useApp();
  if (!line.speaker) {
    return (
      <p className="ml-auto w-fit max-w-[85%] whitespace-pre-wrap break-words rounded-xl rounded-br-sm bg-primary-600 px-3 py-2 text-sm text-white">
        <span className="sr-only">{t.chat.you}: </span>
        {line.text}
      </p>
    );
  }
  return (
    <div className="space-y-2">
      {line.handoffs.map(({ source, target }) => (
        <Aside key={`${source}${target}`} text={t.chat.handoff(source, target)} />
      ))}
      <div className="flex gap-2">
        <Avatar name={line.speaker} small />
        <div className="min-w-0 flex-1 space-y-2">
          <p className="text-xs text-secondary-600">
            {line.speaker}
            {line.byRules && <span title={t.chat.byRulesHint}> · {t.chat.byRules}</span>}
          </p>
          <p className="w-fit whitespace-pre-wrap break-words rounded-xl rounded-tl-sm bg-secondary-100 px-3 py-2 text-sm">
            {line.text}
          </p>
          {line.results.map((card) => (
            <Result key={card.listing.id} card={card} />
          ))}
          {line.results.length > 0 && line.totalFound > line.results.length && (
            <p className="text-xs text-secondary-600">
              {t.chat.found(line.results[line.results.length - 1].number, line.totalFound)}
            </p>
          )}
        </div>
      </div>
    </div>
  );
}

function Result({ card: { number, listing } }: { card: ResultCard }) {
  const { t, language } = useApp();
  const { send, busy } = useChat();
  return (
    <div data-result className="rounded-lg border border-secondary-200 p-3 text-sm">
      <div className="flex items-baseline justify-between gap-2">
        <Rent listing={listing} />
        <span className="text-xs font-semibold text-secondary-600">{number}</span>
      </div>
      <Link to={`/properties/${encodeURIComponent(listing.id)}`} className="font-medium hover:underline">
        {listing.addressLine1}, {listing.city}
      </Link>
      <p className="text-secondary-600">{summary(listing, language).join(' · ')}</p>
      <div className="mt-2 flex gap-4">
        <button
          type="button"
          disabled={busy}
          onClick={() => send(t.chat.aboutOption(number), { type: 'listing', propertyId: listing.id })}
          className="link disabled:opacity-50"
        >
          {t.listing.details}
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={() => send(t.chat.visitOption(number), { type: 'visit', propertyId: listing.id })}
          className="link disabled:opacity-50"
        >
          {t.listing.visit}
        </button>
      </div>
    </div>
  );
}

function Composer() {
  const { t } = useApp();
  const { send, busy, current } = useChat();
  const [text, setText] = useState('');
  const field = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    field.current?.focus();
  }, []);

  function submit() {
    if (!text.trim() || busy || !current) return;
    send(text);
    setText('');
  }
  function onKeyDown(event: KeyboardEvent) {
    if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return;
    event.preventDefault();
    submit();
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
      className="border-t border-secondary-200 p-3"
    >
      <div className="flex items-end gap-2">
        <textarea
          ref={field}
          rows={1}
          maxLength={2000}
          value={text}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={onKeyDown}
          aria-label={t.chat.placeholder}
          placeholder={t.chat.placeholder}
          className="field max-h-32 resize-none"
        />
        <button type="submit" aria-label={t.chat.send} disabled={!text.trim() || busy} className="btn-primary px-3">
          <Send className="h-5 w-5" aria-hidden />
        </button>
      </div>
      <p className="mt-2 text-center text-xs text-secondary-600">{t.chat.notice}</p>
    </form>
  );
}

const AVATARS: Record<string, string> = {
  Alex: 'bg-primary-600',
  Emma: 'bg-accent-700',
  Mike: 'bg-success-700',
};

function Avatar({ name, small = false }: { name: string; small?: boolean }) {
  return (
    <span
      aria-hidden
      className={`flex shrink-0 items-center justify-center rounded-full font-semibold text-white ${AVATARS[name]} ${
        small ? 'h-7 w-7 text-xs' : 'h-9 w-9'
      }`}
    >
      {name[0]}
    </span>
  );
}

function Aside({ text }: { text: string }) {
  return (
    <p className="flex items-center justify-center gap-1 text-xs text-secondary-600">
      <ArrowRight className="h-3 w-3" aria-hidden />
      {text}
    </p>
  );
}

function Chip({ text, onClick, strong = false }: { text: string; onClick: () => void; strong?: boolean }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`rounded-full border px-3 py-1.5 text-left text-sm transition-colors ${
        strong
          ? 'border-primary-600 bg-primary-50 font-medium text-primary-700 hover:bg-primary-100'
          : 'border-secondary-300 text-secondary-800 hover:bg-secondary-100'
      }`}
    >
      {text}
    </button>
  );
}

interface IconButtonProps {
  text: string;
  onClick: () => void;
  disabled?: boolean;
  children: React.ReactNode;
}

function IconButton({ text, onClick, disabled, children }: IconButtonProps) {
  return (
    <button
      type="button"
      aria-label={text}
      title={text}
      onClick={onClick}
      disabled={disabled}
      className="rounded-lg p-2 text-secondary-600 hover:bg-secondary-100 disabled:opacity-50"
    >
      {children}
    </button>
  );
}
