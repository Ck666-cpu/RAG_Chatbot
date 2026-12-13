import { AfterViewChecked, Component, ElementRef, OnInit, inject, input, output, signal, viewChild } from '@angular/core';
import { ApiService, errorMessage } from '../../core/api.service';
import { IconComponent } from '../../shared/icon.component';

export interface PassageMatch { before: string; match: string; after: string; }

/**
 * Finds `excerpt` inside `text`, ignoring differences in whitespace and case
 * (extraction and chunking reflow lines). Tries the start of the excerpt first,
 * then shorter pieces. Returns null when the passage cannot be located.
 */
export function findPassage(text: string, excerpt: string): PassageMatch | null {
  if (!text || !excerpt) return null;

  // normalised text + a map from each normalised character back to the original index
  let norm = '';
  const map: number[] = [];
  let lastWasSpace = true;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (/\s/.test(ch)) {
      if (!lastWasSpace) { norm += ' '; map.push(i); lastWasSpace = true; }
    } else {
      norm += ch.toLowerCase(); map.push(i); lastWasSpace = false;
    }
  }
  const needleFull = excerpt.replace(/\s+/g, ' ').trim().toLowerCase();
  const candidates = [needleFull, needleFull.slice(0, 160), needleFull.slice(0, 80), needleFull.slice(0, 40)]
    .map(s => s.trim()).filter((s, i, all) => s.length >= 12 && all.indexOf(s) === i);

  for (const needle of candidates) {
    const at = norm.indexOf(needle);
    if (at < 0) continue;
    // extend to the whole excerpt length when only a prefix matched
    const endNorm = Math.min(norm.length, at + Math.max(needle.length, Math.min(needleFull.length, norm.length - at)));
    const start = map[at];
    const end = (map[endNorm - 1] ?? text.length - 1) + 1;
    return { before: text.slice(0, start), match: text.slice(start, end), after: text.slice(end) };
  }
  return null;
}

/** Side panel showing a document with the cited passage highlighted. Text is rendered as text, never HTML. */
@Component({
  selector: 'app-document-viewer',
  imports: [IconComponent],
  template: `
    <div class="overlay" (click)="closed.emit()"></div>
    <aside class="panel" role="dialog" [attr.aria-label]="'Document ' + fileName()" (keydown.escape)="closed.emit()">
      <header>
        <div class="title"><app-icon name="docs" /> <span>{{ fileName() }}</span></div>
        <button class="btn ghost icon" (click)="closed.emit()" aria-label="Close"><app-icon name="close" /></button>
      </header>
      @if (location()) { <div class="loc">Cited: {{ location() }}</div> }
      <div class="body" #body>
        @if (loading()) {
          <div class="empty"><span class="spinner"></span></div>
        } @else if (error()) {
          <div class="alert error">{{ error() }}</div>
        } @else {
          @if (!passage()) { <div class="alert info">The exact passage could not be located; showing the whole document.</div> }
          @if (truncated()) { <div class="alert info">This document is very long; only the beginning is shown.</div> }
          <pre class="doc">@if (passage(); as p) {{{ p.before }}<mark #mark>{{ p.match }}</mark>{{ p.after }}} @else {{{ text() }}}</pre>
        }
      </div>
    </aside>
  `,
  styles: [`
    .overlay { position: fixed; inset: 0; background: rgba(0,0,0,.35); z-index: 50; }
    .panel { position: fixed; top: 0; right: 0; bottom: 0; width: min(720px, 100vw); background: var(--surface); z-index: 51; display: flex; flex-direction: column; box-shadow: var(--shadow); }
    header { display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 14px 18px; border-bottom: 1px solid var(--border); }
    .title { display: flex; align-items: center; gap: 8px; font-weight: 700; min-width: 0; }
    .title span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .loc { padding: 8px 18px; font-size: 13px; color: var(--text-2); background: var(--surface-2); border-bottom: 1px solid var(--border); }
    .body { flex: 1; overflow: auto; padding: 16px 18px; }
    .body .alert { margin-bottom: 12px; }
    .doc { white-space: pre-wrap; word-break: break-word; font: 14px/1.65 'Manrope', system-ui, sans-serif; margin: 0; color: var(--text); }
    mark { background: var(--warn-soft); color: var(--text); border-radius: 4px; padding: 2px 0; box-shadow: 0 0 0 2px var(--warn-soft); }
  `],
})
export class DocumentViewerComponent implements OnInit, AfterViewChecked {
  private api = inject(ApiService);
  fileName = input.required<string>();
  excerpt = input<string>('');
  location = input<string>('');
  closed = output<void>();

  private markEl = viewChild<ElementRef<HTMLElement>>('mark');
  loading = signal(true);
  error = signal<string | null>(null);
  text = signal('');
  truncated = signal(false);
  passage = signal<PassageMatch | null>(null);
  private scrolled = false;

  async ngOnInit() {
    try {
      const res = await this.api.documentText(this.fileName());
      this.text.set(res.text);
      this.truncated.set(res.truncated);
      this.passage.set(findPassage(res.text, this.excerpt()));
    } catch (e) {
      this.error.set(errorMessage(e));
    } finally {
      this.loading.set(false);
    }
  }

  ngAfterViewChecked() {
    const mark = this.markEl()?.nativeElement;
    if (mark && !this.scrolled) {
      this.scrolled = true;
      mark.scrollIntoView({ block: 'center' });
    }
  }
}
