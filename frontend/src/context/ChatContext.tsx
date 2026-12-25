import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from 'react';
import { useApp } from '@/context/AppContext';
import { api, codeOf } from '@/services/api';
import { recall, remember } from '@/services/browser';
import type {
  Action,
  AgentMessage,
  AgentMode,
  AgentName,
  ChatReply,
  Handoff,
  ResultCard,
} from '@/types/agent';
import type { Property } from '@/types/property';

const SPEAKERS: Record<AgentName, string> = {
  search_agent: 'Alex',
  property_agent: 'Emma',
  scheduling_agent: 'Mike',
};
const MODE_OF: Record<AgentName, AgentMode> = {
  search_agent: 'general',
  property_agent: 'details',
  scheduling_agent: 'schedule',
};

/** One line on the screen. */
export interface Line {
  id: number;
  /** An agent, or null when the customer wrote it. */
  speaker: string | null;
  text: string;
  handoffs: Handoff[];
  results: ResultCard[];
  totalFound: number;
  byRules: boolean;
}

interface Failure {
  code: string;
  retry: () => void;
}

interface ChatContextValue {
  isOpen: boolean;
  open: () => void;
  close: () => void;
  restart: () => void;
  /** Talk about a listing, in the same conversation if there is one. */
  talkAbout: (listing: Property, type: 'listing' | 'visit') => void;
  send: (text: string, action?: Action) => void;
  /** Read again what the agents know, after the visit form was sent. */
  visitSent: () => void;
  lines: Line[];
  /** The last answer: who is talking, the chosen listing, the visit form, the suggestions. */
  current: ChatReply | null;
  busy: boolean;
  expired: boolean;
  failure: Failure | null;
}

const ChatContext = createContext<ChatContextValue | null>(null);

let lastId = 0;

function plainLine(message: AgentMessage): Line {
  const speaker = message.role === 'user' ? null : SPEAKERS[message.agent ?? 'search_agent'];
  return {
    id: ++lastId,
    speaker,
    text: message.content,
    handoffs: [],
    results: [],
    totalFound: 0,
    byRules: false,
  };
}

function replyLine(reply: ChatReply): Line {
  const { handoffs, results, totalFound } = reply;
  return { ...plainLine(reply.message), handoffs, results, totalFound };
}

/** Keeps the conversation while the customer moves between pages. */
export function ChatProvider({ children }: { children: ReactNode }) {
  const { language, mode, t } = useApp();
  const [isOpen, setOpen] = useState(false);
  const [lines, setLines] = useState<Line[]>([]);
  const [current, setCurrent] = useState<ChatReply | null>(null);
  const [busy, setBusy] = useState(false);
  const [expired, setExpired] = useState(false);
  const [failure, setFailure] = useState<Failure | null>(null);
  const spokenLanguage = useRef(language);

  const saved = `chat-${mode}`;
  const talking = lines.some((line) => line.speaker === null);

  async function run(work: () => Promise<void>): Promise<void> {
    setBusy(true);
    setFailure(null);
    try {
      await work();
    } catch (error) {
      setFailure({ code: codeOf(error), retry: () => void run(work) });
    } finally {
      setBusy(false);
    }
  }

  async function begin(agentMode: AgentMode, propertyId?: string): Promise<ChatReply> {
    if (current) void api.endChat(current.sessionId).catch(() => undefined);
    spokenLanguage.current = language;
    const reply = await api.startChat(mode, { agentMode, propertyId, language });
    remember(saved, reply.sessionId, 'sessionStorage');
    setCurrent(reply);
    return reply;
  }

  function start(agentMode: AgentMode, propertyId?: string): void {
    setExpired(false);
    void run(async () => setLines([replyLine(await begin(agentMode, propertyId))]));
  }

  async function restore(sessionId: string): Promise<void> {
    try {
      const history = await api.history(sessionId);
      setLines([...history.messages.slice(0, -1).map(plainLine), replyLine(history.current)]);
      setCurrent(history.current);
    } catch (error) {
      if (codeOf(error) !== 'session_not_found') throw error;
      remember(saved, null, 'sessionStorage');
    }
  }

  async function deliver(message: string, action?: Action): Promise<void> {
    if (!current) return;
    let reply: ChatReply;
    try {
      reply = await api.sendMessage({ sessionId: current.sessionId, message, action });
    } catch (error) {
      if (codeOf(error) !== 'session_not_found') throw error;
      const { sessionId } = await begin('general');
      setExpired(true);
      reply = await api.sendMessage({ sessionId, message, action });
    }
    setCurrent(reply);
    setLines((old) => [...old, { ...replyLine(reply), byRules: reply.answeredBy === 'rules' }]);
  }

  function send(text: string, action?: Action): void {
    const message = text.trim();
    if (!message || busy || !current) return;
    setLines((old) => [...old, plainLine({ role: 'user', content: message, agent: null })]);
    void run(() => deliver(message, action));
  }

  function talkAbout(listing: Property, type: 'listing' | 'visit'): void {
    setOpen(true);
    if (busy) return;
    if (talking) {
      const say = type === 'visit' ? t.chat.visitAddress : t.chat.aboutAddress;
      send(say(listing.addressLine1), { type, propertyId: listing.id });
    } else {
      start(type === 'visit' ? 'schedule' : 'details', listing.id);
    }
  }

  function visitSent(): void {
    if (!current) return;
    void run(async () => {
      const history = await api.history(current.sessionId);
      setCurrent(history.current);
      setLines((old) => [...old, replyLine(history.current)]);
    });
  }

  // A reload does not lose the conversation
  useEffect(() => {
    const sessionId = recall<string>(saved, 'sessionStorage');
    if (sessionId) void run(() => restore(sessionId));
  }, [saved]);

  // An open panel always has a conversation
  useEffect(() => {
    if (isOpen && !current && !busy && !failure) start('general');
  }, [isOpen, current, busy, failure]);

  // While there is only the welcome, it follows the language of the page
  useEffect(() => {
    if (!current || talking || busy || spokenLanguage.current === language) return;
    start(MODE_OF[current.message.agent ?? 'search_agent'], current.selected?.id);
  }, [language]);

  return (
    <ChatContext.Provider
      value={{
        isOpen,
        open: () => setOpen(true),
        close: () => setOpen(false),
        restart: () => start('general'),
        talkAbout,
        send,
        visitSent,
        lines,
        current,
        busy,
        expired,
        failure,
      }}
    >
      {children}
    </ChatContext.Provider>
  );
}

export function useChat(): ChatContextValue {
  const context = useContext(ChatContext);
  if (!context) throw new Error('useChat needs a ChatProvider above it');
  return context;
}
