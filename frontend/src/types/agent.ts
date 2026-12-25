import type { Property } from './property';

export type AgentName = 'search_agent' | 'property_agent' | 'scheduling_agent';
export type AgentMode = 'general' | 'details' | 'schedule';

/** A click says exactly what the customer wants, so the router does not have to guess. */
export interface Action {
  type: 'search' | 'listing' | 'visit';
  propertyId?: string;
}

export interface AgentMessage {
  role: 'user' | 'assistant';
  content: string;
  agent: AgentName | null;
}

export interface Handoff {
  source: string;
  target: string;
}

export interface ResultCard {
  number: number;
  listing: Property;
}

export interface VisitDraft {
  propertyId: string;
  day: string;
  at: string;
}

export interface ChatReply {
  sessionId: string;
  message: AgentMessage;
  agentName: string;
  handoffs: Handoff[];
  results: ResultCard[];
  totalFound: number;
  selected: Property | null;
  visitDraft: VisitDraft | null;
  suggestions: string[];
  answeredBy: 'model' | 'rules';
}

export interface History {
  messages: AgentMessage[];
  current: ChatReply;
}
