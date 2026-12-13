import { ApiError } from './api.service';

/** The fixed "no information" / "out of scope" replies, in English, Malay and Chinese. */
export const REFUSAL = /^(no relevant info(r)?mation found|this chatbot (is limited to|answers questions about) kuala lumpur|tiada maklumat berkaitan|chatbot ini hanya menjawab|未找到相关信息|本聊天机器人只回答)/i;

export function isRefusal(text: string | null | undefined): boolean {
  return REFUSAL.test((text ?? '').trim());
}

/** The stream broke for a reason a plain request might not hit (proxy, tunnel, network). */
export class StreamFailure extends Error {
  constructor(message: string, public transport: boolean) { super(message); }
}

/** Should a failed stream be retried as a plain (non-streaming) request? Never for 4xx. */
export function isTransportFailure(e: unknown): boolean {
  if (e instanceof StreamFailure) return e.transport;
  if (e instanceof ApiError) return e.status === 0 || e.status >= 500;
  return e instanceof TypeError;   // fetch network error, or a body the proxy cut off
}
