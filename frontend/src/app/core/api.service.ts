import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { firstValueFrom } from 'rxjs';
import { environment } from '../../environments/environment';
import {
  ChartPoint, ChatMessage, ChatSession, DemoInfo, DocSummary, Evidence, FeedbackSummary,
  RbacMetrics, StreamEvent, SystemLog, User,
} from './models';

/** Typed wrapper around the FastAPI backend. All paths are relative to environment.apiBase. */
@Injectable({ providedIn: 'root' })
export class ApiService {
  private http = inject(HttpClient);
  readonly base = environment.apiBase;

  private get<T>(path: string) { return firstValueFrom(this.http.get<T>(this.base + path)); }
  private post<T>(path: string, body: unknown) { return firstValueFrom(this.http.post<T>(this.base + path, body)); }
  private put<T>(path: string, body: unknown) { return firstValueFrom(this.http.put<T>(this.base + path, body)); }
  private del<T>(path: string) { return firstValueFrom(this.http.delete<T>(this.base + path)); }

  // auth
  login(username: string, password: string) {
    return this.post<{ access_token: string; user: User }>('/auth/login', { username, password });
  }
  logout() { return this.post('/auth/logout', {}); }
  demoInfo() { return this.get<DemoInfo>('/demo/info'); }

  // chat sessions
  sessions() { return this.get<ChatSession[]>('/chat/sessions'); }
  messages(sessionId: number) { return this.get<ChatMessage[]>(`/chat/sessions/${sessionId}/messages`); }
  deleteSession(id: number) { return this.del(`/chat/sessions/${id}`); }
  pinSession(id: number, pinned: boolean) { return this.put(`/chat/sessions/${id}/pin`, { pinned }); }
  renameSession(id: number, title: string) { return this.put(`/chat/sessions/${id}/title`, { title }); }
  clearSessions() { return this.del('/chat/sessions'); }
  feedback(messageId: number, rating: 1 | -1, comment?: string) {
    return this.post(`/chat/messages/${messageId}/feedback`, { rating, comment: comment ?? null });
  }
  feedbackSummary() { return this.get<FeedbackSummary>('/chat/feedback/summary'); }

  // documents
  myDocuments() { return this.get<{ files: string[] }>('/crag/documents/my'); }
  allDocuments() { return this.get<{ files: string[] }>('/crag/documents'); }
  deleteDocument(name: string) { return this.del(`/crag/documents/${encodeURIComponent(name)}`); }
  documentAccess(name: string) { return this.get<{ usernames: string[] }>(`/crag/documents/${encodeURIComponent(name)}/access`); }
  setDocumentAccess(name: string, usernames: string[]) {
    return this.put(`/crag/documents/${encodeURIComponent(name)}/access`, { usernames });
  }
  ingest(file: File) {
    const form = new FormData();
    form.append('file', file, file.name);
    return this.post<{ message: string; filename: string }>('/crag/ingest', form);
  }
  summarize(fileName: string, mode: 'summary' | 'infographic', focus?: string) {
    return this.post<DocSummary>('/crag/document_summary', { file_name: fileName, mode, focus: focus || null });
  }
  /** Non-streaming answer; used when a proxy or tunnel blocks Server-Sent Events. */
  query(body: { question: string; session_id: number | null; file_filter: string | null }) {
    return this.post<{
      session_id: number; message_id: number | null; answer: string; sources: string[];
      evidence: Evidence[]; bleu_score: number; grounding_score?: number | null; confidence: number;
    }>('/crag/query', body);
  }
  followups(messageId: number) {
    return this.post<{ suggestions: string[] }>('/crag/followups', { message_id: messageId });
  }
  documentText(name: string) {
    return this.get<{ file_name: string; text: string; truncated: boolean }>(`/crag/documents/${encodeURIComponent(name)}/text`);
  }
  visualize(text: string, hint = 'visualize this data as a chart') {
    return this.post<{ chart_data: ChartPoint[]; summary: string }>('/crag/visualize', { text, hint });
  }

  // users
  users() { return this.get<User[]>('/users'); }
  createUser(body: { username: string; password: string; role: string; name: string; email: string }) {
    return this.post<User>('/users', body);
  }
  updateUser(username: string, body: { name?: string; email?: string; password?: string }) {
    return this.put<User>(`/users/${encodeURIComponent(username)}`, body);
  }
  updateRole(username: string, role: string) { return this.put<User>(`/users/${encodeURIComponent(username)}/role`, { role }); }
  deleteUser(username: string) { return this.del(`/users/${encodeURIComponent(username)}`); }

  // admin
  logs() { return this.get<SystemLog[]>('/admin/logs'); }
  clearLogs() { return this.del('/admin/logs'); }
  rbacMetrics() { return this.get<RbacMetrics>('/admin/rbac/metrics'); }
  simulate(role: string, endpoint: string, method: string) {
    return this.post<{ allowed: boolean; detail: string }>('/admin/rbac/simulate', {
      simulate_role: role, simulate_endpoint: endpoint, simulate_method: method,
    });
  }

  /**
   * Streams an answer from /crag/query_stream (Server-Sent Events over a POST).
   * Abort the signal to stop generation; the backend then saves nothing.
   */
  async *queryStream(
    body: { question: string; session_id: number | null; file_filter: string | null },
    token: string | null,
    signal: AbortSignal,
  ): AsyncGenerator<StreamEvent> {
    const res = await fetch(this.base + '/crag/query_stream', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      body: JSON.stringify(body),
      signal,
    });
    if (!res.ok || !res.body) {
      let detail = `${res.status}`;
      try { detail = (await res.json()).detail ?? detail; } catch { /* not json */ }
      throw new ApiError(res.status, String(detail));
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let sep: number;
      while ((sep = buffer.indexOf('\n\n')) >= 0) {
        const frame = buffer.slice(0, sep);
        buffer = buffer.slice(sep + 2);
        for (const line of frame.split('\n')) {
          if (line.startsWith('data: ')) yield JSON.parse(line.slice(6)) as StreamEvent;
        }
      }
    }
  }
}

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

/** Human-readable message from an HttpErrorResponse / ApiError / anything. */
export function errorMessage(err: unknown): string {
  const e = err as { error?: { detail?: unknown }; message?: string; status?: number };
  const detail = e?.error?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) return detail.map((d: { msg?: string }) => d.msg).filter(Boolean).join('; ');
  if (e?.status === 0) return 'Cannot reach the server.';
  return e?.message || 'Something went wrong.';
}
