export type Role = 'master' | 'admin' | 'staff';

export interface User {
  username: string;
  role: Role;
  name: string;
  email: string;
  created_at: string;
  last_login?: string | null;
}

export interface Evidence {
  file_name: string;
  page_label?: string | null;
  clause?: string | null;
  score: number;
  excerpt: string;
}

export interface ChatSession {
  id: number;
  username?: string;
  title: string;
  created_at: string;
  pinned: number;
}

export interface ChartPoint {
  label: string;
  value: number;
  chart_type: 'bar' | 'line' | 'pie';
}

export interface ChatMessage {
  id?: number | null;
  role: 'user' | 'assistant' | 'system';
  content: string;
  timestamp?: string;
  sources?: string[];
  confidence?: number | null;
  bleu_score?: number | null;
  grounding_score?: number | null;
  evidence?: Evidence[];
  feedback?: number | null;
  language?: string;
  // client-side only
  followups?: string[];
  streaming?: boolean;
  status?: string;
  refused?: boolean;
  chart?: { data: ChartPoint[]; summary: string } | null;
}

export type StreamEvent =
  | { type: 'status'; stage: string; message: string }
  | { type: 'delta'; text: string }
  | { type: 'error'; message: string }
  | {
      type: 'final';
      session_id: number;
      message_id: number | null;
      answer: string;
      refused?: boolean;
      language?: string;
      sources: string[];
      evidence: Evidence[];
      grounding_score?: number | null;
      bleu_score?: number | null;
      confidence: number;
    };

export interface DocSummary {
  ok: boolean;
  mode: 'summary' | 'infographic';
  file_name: string;
  text?: string;
  error?: string;
  infographic_raw?: string;
  infographic?: {
    title?: string;
    one_liner?: string;
    layout_type?: string;
    table_data?: { headers: string[]; rows: (string | number)[][] };
    cards?: { heading: string; bullets: string[] }[];
    key_terms?: { term: string; meaning: string }[];
    quick_faq?: { q: string; a: string }[];
  };
}

export interface SystemLog {
  id: number;
  timestamp: string;
  level: string;
  endpoint: string | null;
  username: string | null;
  request_payload: string | null;
  error_message: string;
  traceback: string | null;
}

export interface RbacMetrics {
  total_allowed: number;
  total_denied: number;
  role_distribution: Record<string, number>;
  trend_data: { date: string; action: string; count: number }[];
  recent_denials: { timestamp: string; username: string; role: string; endpoint: string; method: string }[];
}

export interface FeedbackSummary {
  total: number;
  helpful: number;
  not_helpful: number;
  helpful_rate: number | null;
  recent_negative: { message_id: number; username: string; rating: number; comment: string | null; created_at: string; content: string }[];
}

export interface DemoInfo {
  enabled: boolean;
  username?: string;
  password?: string;
}
