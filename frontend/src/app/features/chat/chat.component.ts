import { Component, ElementRef, OnDestroy, OnInit, computed, inject, signal, viewChild } from '@angular/core';
import { DecimalPipe } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ApiService, errorMessage } from '../../core/api.service';
import { REFUSAL, StreamFailure, isTransportFailure } from '../../core/chat-rules';
import { AuthService } from '../../core/auth.service';
import { ChatMessage, ChatSession, Evidence } from '../../core/models';
import { ChartComponent } from '../../shared/chart.component';
import { IconComponent } from '../../shared/icon.component';
import { MarkdownPipe } from '../../shared/markdown.pipe';
import { ToastService } from '../../shared/toast.service';
import { DocumentViewerComponent } from './document-viewer.component';
import { SummaryPanelComponent } from './summary-panel.component';

const SUGGESTIONS = [
  'What is the notice period for early termination?',
  'How much security deposit is usually paid when renting in KL?',
  'Which LRT station is nearest to Bangsar South?',
  'What is the stamp duty on a RM600,000 property?',
  'Who pays for air-conditioner servicing?',
  'What is Bukit Jalil known for?',
];


@Component({
  selector: 'app-chat',
  imports: [FormsModule, DecimalPipe, IconComponent, MarkdownPipe, ChartComponent, SummaryPanelComponent, DocumentViewerComponent],
  templateUrl: './chat.component.html',
  styleUrl: './chat.component.scss',
})
export class ChatComponent implements OnInit, OnDestroy {
  private api = inject(ApiService);
  private auth = inject(AuthService);
  private toast = inject(ToastService);
  private scroller = viewChild<ElementRef<HTMLElement>>('scroller');
  private composerEl = viewChild<ElementRef<HTMLTextAreaElement>>('composer');

  readonly suggestions = SUGGESTIONS;
  sessions = signal<ChatSession[]>([]);
  activeId = signal<number | null>(null);
  messages = signal<ChatMessage[]>([]);
  documents = signal<string[]>([]);
  scope = signal<string>('');
  draft = '';
  busy = signal(false);
  loadingMessages = signal(false);
  renamingId = signal<number | null>(null);
  renameText = '';
  openEvidence = signal<Set<number>>(new Set());
  chartLoading = signal<number | null>(null);
  showSummary = signal(false);
  viewer = signal<{ fileName: string; excerpt: string; location: string } | null>(null);
  loadingFollowups = signal<number | null>(null);
  showSessions = signal(false);

  private abort: AbortController | null = null;

  activeTitle = computed(() => this.sessions().find(s => s.id === this.activeId())?.title ?? 'New conversation');
  lastAssistantIndex = computed(() => {
    const m = this.messages();
    for (let i = m.length - 1; i >= 0; i--) if (m[i].role === 'assistant') return i;
    return -1;
  });

  async ngOnInit() {
    await Promise.all([this.loadSessions(), this.loadDocuments()]);
  }

  ngOnDestroy() { this.abort?.abort(); }

  // data loading
  async loadSessions() {
    try { this.sessions.set(await this.api.sessions()); } catch (e) { this.toast.error(errorMessage(e)); }
  }

  async loadDocuments() {
    try { this.documents.set((await this.api.myDocuments()).files); } catch { this.documents.set([]); }
  }

  async open(session: ChatSession) {
    if (this.busy()) return;
    this.activeId.set(session.id);
    this.showSessions.set(false);
    this.loadingMessages.set(true);
    this.openEvidence.set(new Set());
    try {
      const msgs = await this.api.messages(session.id);
      this.messages.set(msgs.map(m => ({ ...m, refused: m.role === 'assistant' && REFUSAL.test(m.content.trim()) })));
      this.scrollToBottom();
    } catch (e) {
      this.toast.error(errorMessage(e));
    } finally {
      this.loadingMessages.set(false);
    }
  }

  newChat() {
    if (this.busy()) return;
    this.activeId.set(null);
    this.messages.set([]);
    this.showSessions.set(false);
    setTimeout(() => this.composerEl()?.nativeElement.focus());
  }

  // sending
  onKey(e: KeyboardEvent) {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      this.send();
    }
  }

  ask(text: string) { this.draft = text; this.send(); }

  regenerate() {
    const lastUser = [...this.messages()].reverse().find(m => m.role === 'user');
    if (lastUser) this.ask(lastUser.content);
  }

  stop() { this.abort?.abort(); }

  async send() {
    const question = this.draft.trim();
    if (!question || this.busy()) return;
    this.draft = '';
    this.busy.set(true);
    this.abort = new AbortController();

    const assistant: ChatMessage = { role: 'assistant', content: '', streaming: true, status: 'Thinking…' };
    this.messages.update(m => [...m, { role: 'user', content: question, timestamp: new Date().toISOString() }, assistant]);
    this.scrollToBottom();

    const body = { question, session_id: this.activeId(), file_filter: this.scope() || null };
    let gotFinal = false;
    let gotText = false;
    try {
      const stream = this.api.queryStream(body, this.auth.token(), this.abort.signal);
      for await (const ev of stream) {
        if (ev.type === 'status') this.patchLast({ status: ev.message });
        else if (ev.type === 'delta') {
          gotText = true;
          this.patchLast(m => ({ content: m.content + ev.text, status: undefined }));
          this.scrollToBottom();
        } else if (ev.type === 'error') throw new StreamFailure(ev.message, false);
        else if (ev.type === 'final') {
          gotFinal = true;
          this.applyFinal(ev.session_id, {
            id: ev.message_id, content: ev.answer, sources: ev.sources, evidence: ev.evidence, confidence: ev.confidence,
            grounding_score: ev.grounding_score ?? null, refused: ev.refused ?? REFUSAL.test(ev.answer.trim()),
            language: ev.language,
          });
        }
      }
      if (!gotFinal) throw new StreamFailure('The connection closed before the answer finished.', true);
    } catch (e) {
      if ((e as Error).name === 'AbortError') {
        this.patchLast(m => ({ streaming: false, status: undefined, content: m.content ? m.content + '\n\n_Stopped._' : '_Stopped before an answer was generated._' }));
      } else if (!gotFinal && !gotText && isTransportFailure(e)) {
        // Some proxies and tunnels block or cut Server-Sent Events. Nothing was saved
        // yet, so ask again without streaming and show the whole answer at once.
        await this.fallbackQuery(body);
      } else {
        this.patchLast({ streaming: false, status: undefined, content: `⚠️ ${errorMessage(e)}` });
      }
    } finally {
      this.patchLast({ streaming: false });
      this.busy.set(false);
      this.abort = null;
      this.scrollToBottom();
    }
  }

  private async fallbackQuery(body: { question: string; session_id: number | null; file_filter: string | null }) {
    this.patchLast({ status: 'Waiting for the full answer…' });
    try {
      const r = await this.api.query(body);
      this.applyFinal(r.session_id, {
        id: r.message_id, content: r.answer, sources: r.sources, evidence: r.evidence, confidence: r.confidence,
        grounding_score: r.grounding_score ?? null, refused: REFUSAL.test(r.answer.trim()),
      });
    } catch (e) {
      this.patchLast({ streaming: false, status: undefined, content: `⚠️ ${errorMessage(e)}` });
    }
  }

  private applyFinal(sessionId: number, patch: Partial<ChatMessage>) {
    this.patchLast({ ...patch, streaming: false, status: undefined, timestamp: new Date().toISOString() });
    if (patch.id && !patch.refused && patch.evidence?.length) this.loadFollowups(this.messages().length - 1);
    if (this.activeId() !== sessionId) {
      this.activeId.set(sessionId);
      this.loadSessions();
    }
  }

  private patchLast(patch: Partial<ChatMessage> | ((m: ChatMessage) => Partial<ChatMessage>)) {
    this.messages.update(list => {
      const copy = [...list];
      const last = copy[copy.length - 1];
      if (!last) return list;
      copy[copy.length - 1] = { ...last, ...(typeof patch === 'function' ? patch(last) : patch) };
      return copy;
    });
  }

  private scrollToBottom() {
    setTimeout(() => {
      const el = this.scroller()?.nativeElement;
      if (el) el.scrollTop = el.scrollHeight;
    });
  }

  // answer actions
  toggleEvidence(i: number) {
    this.openEvidence.update(s => {
      const n = new Set(s);
      n.has(i) ? n.delete(i) : n.add(i);
      return n;
    });
  }

  async rate(i: number, rating: 1 | -1) {
    const m = this.messages()[i];
    if (!m.id) return;
    const next = m.feedback === rating ? m.feedback : rating;
    try {
      await this.api.feedback(m.id, next as 1 | -1);
      this.messages.update(list => list.map((x, j) => (j === i ? { ...x, feedback: next } : x)));
      this.toast.success(rating === 1 ? 'Thanks — marked as helpful.' : 'Thanks — this helps improve the answers.');
    } catch (e) { this.toast.error(errorMessage(e)); }
  }

  async chart(i: number) {
    const m = this.messages()[i];
    this.chartLoading.set(i);
    try {
      const res = await this.api.visualize(m.content);
      this.messages.update(list => list.map((x, j) => (j === i ? { ...x, chart: { data: res.chart_data, summary: res.summary } } : x)));
    } catch (e) {
      const msg = errorMessage(e);
      this.toast.error(msg.includes('No chartable') ? 'There are no numbers in this answer to chart.' : msg);
    } finally {
      this.chartLoading.set(null);
    }
  }

  /** Follow-up suggestions for an answer; loaded after it is shown, never blocking it. */
  async loadFollowups(i: number) {
    const m = this.messages()[i];
    if (!m?.id) return;
    this.loadingFollowups.set(i);
    try {
      const res = await this.api.followups(m.id);
      this.messages.update(list => list.map((x, j) => (j === i ? { ...x, followups: res.suggestions } : x)));
      if (res.suggestions.length) this.scrollToBottom();
    } catch {
      /* suggestions are optional */
    } finally {
      if (this.loadingFollowups() === i) this.loadingFollowups.set(null);
    }
  }

  openDocument(ev: Evidence) {
    this.viewer.set({ fileName: ev.file_name, excerpt: ev.excerpt, location: this.location(ev) });
  }

  location(ev: Evidence) {
    const parts = [];
    if (ev.page_label && ev.page_label !== 'doc') parts.push(`Page ${ev.page_label}`);
    if (ev.clause) parts.push(/^\d/.test(ev.clause) ? `Clause ${ev.clause}` : ev.clause);
    return parts.join(' · ');
  }

  closestDocs(m: ChatMessage) {
    return [...new Set((m.evidence ?? []).map(e => e.file_name))].slice(0, 3);
  }

  level(v: number | null | undefined) {
    const x = v ?? 0;
    return x >= 0.65 ? 'high' : x >= 0.35 ? 'medium' : 'low';
  }

  // session actions
  startRename(s: ChatSession, e: Event) {
    e.stopPropagation();
    this.renamingId.set(s.id);
    this.renameText = s.title;
  }

  async saveRename(s: ChatSession) {
    const title = this.renameText.trim();
    this.renamingId.set(null);
    if (!title || title === s.title) return;
    try { await this.api.renameSession(s.id, title); await this.loadSessions(); } catch (e) { this.toast.error(errorMessage(e)); }
  }

  async togglePin(s: ChatSession, e: Event) {
    e.stopPropagation();
    try { await this.api.pinSession(s.id, !s.pinned); await this.loadSessions(); } catch (err) { this.toast.error(errorMessage(err)); }
  }

  async remove(s: ChatSession, e: Event) {
    e.stopPropagation();
    if (!confirm(`Delete "${s.title}"? This cannot be undone.`)) return;
    try {
      await this.api.deleteSession(s.id);
      if (this.activeId() === s.id) this.newChat();
      await this.loadSessions();
    } catch (err) { this.toast.error(errorMessage(err)); }
  }

  exportMarkdown() {
    const lines = [`# ${this.activeTitle()}`, ''];
    for (const m of this.messages()) {
      lines.push(`### ${m.role === 'user' ? 'You' : 'Assistant'}${m.timestamp ? ` _${m.timestamp}_` : ''}`, '', m.content, '');
      if (m.role === 'assistant' && m.evidence?.length && !m.refused) {
        lines.push('**Sources**', '');
        for (const ev of m.evidence) {
          const loc = this.location(ev);
          lines.push(`- ${ev.file_name}${loc ? ` (${loc})` : ''}`);
          if (ev.excerpt) lines.push(`  > ${ev.excerpt.replace(/\s+/g, ' ').slice(0, 300)}`);
        }
        lines.push('');
      }
    }
    const blob = new Blob([lines.join('\n')], { type: 'text/markdown' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `chat-${this.activeId() ?? 'new'}.md`;
    a.click();
    URL.revokeObjectURL(a.href);
  }
}
