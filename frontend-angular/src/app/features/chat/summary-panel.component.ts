import { Component, OnInit, inject, input, output, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ApiService, errorMessage } from '../../core/api.service';
import { DocSummary } from '../../core/models';
import { IconComponent } from '../../shared/icon.component';
import { MarkdownPipe } from '../../shared/markdown.pipe';

/** Side panel: summary or infographic of one document. */
@Component({
  selector: 'app-summary-panel',
  imports: [FormsModule, IconComponent, MarkdownPipe],
  template: `
    <div class="overlay" (click)="closed.emit()"></div>
    <aside class="panel" role="dialog" aria-label="Summarise a document" (keydown.escape)="closed.emit()">
      <header>
        <h2>Summarise a document</h2>
        <button class="btn ghost icon" (click)="closed.emit()" aria-label="Close"><app-icon name="close" /></button>
      </header>
      <form class="controls" (ngSubmit)="run()">
        <div class="field">
          <label for="sd">Document</label>
          <select id="sd" class="input" name="doc" [(ngModel)]="doc" required>
            @for (d of documents(); track d) { <option [value]="d">{{ d }}</option> }
          </select>
        </div>
        <div class="field">
          <label for="sf">Focus <span class="muted">(optional)</span></label>
          <input id="sf" class="input" name="focus" [(ngModel)]="focus" placeholder="e.g. deposits, termination" />
        </div>
        <div class="seg" role="radiogroup" aria-label="Output">
          <button type="button" class="btn sm" [class.active]="mode === 'infographic'" (click)="mode = 'infographic'">Infographic</button>
          <button type="button" class="btn sm" [class.active]="mode === 'summary'" (click)="mode = 'summary'">Summary</button>
        </div>
        <button class="btn primary" type="submit" [disabled]="loading() || !doc">
          @if (loading()) { <span class="spinner"></span> Generating… } @else { Generate }
        </button>
      </form>

      <div class="result">
        @if (error()) { <div class="alert error">{{ error() }}</div> }
        @if (result(); as r) {
          @if (r.mode === 'summary') {
            <div class="md" [innerHTML]="r.text || '_No content returned._' | markdown"></div>
          } @else {
          @if (r.infographic; as info) {
            <h3 class="ig-title">{{ info.title || 'Document insight' }}</h3>
            @if (info.one_liner) { <p class="muted">{{ info.one_liner }}</p> }
            @if (info.table_data?.headers?.length && info.table_data?.rows?.length) {
              <div class="table-wrap"><table class="table">
                <thead><tr>@for (h of info.table_data!.headers; track $index) { <th>{{ h }}</th> }</tr></thead>
                <tbody>@for (row of info.table_data!.rows; track $index) { <tr>@for (c of row; track $index) { <td>{{ c }}</td> }</tr> }</tbody>
              </table></div>
            }
            <div class="cards">
              @for (c of info.cards ?? []; track $index) {
                <div class="ig-card"><h3>{{ c.heading }}</h3><ul>@for (b of c.bullets; track $index) { <li>{{ b }}</li> }</ul></div>
              }
            </div>
            @if (info.key_terms?.length) {
              <h3>Key terms</h3>
              <dl class="terms">@for (t of info.key_terms; track $index) { <dt>{{ t.term }}</dt><dd>{{ t.meaning }}</dd> }</dl>
            }
            @if (info.quick_faq?.length) {
              <h3>Quick FAQ</h3>
              @for (q of info.quick_faq; track $index) { <details><summary>{{ q.q }}</summary><div class="md" [innerHTML]="q.a | markdown"></div></details> }
            }
          } @else {
            <div class="alert error">Could not build the infographic: {{ r.error || 'no content returned' }}</div>
            @if (r.infographic_raw) { <pre class="raw">{{ r.infographic_raw }}</pre> }
          }
          }
        }
      </div>
    </aside>
  `,
  styles: [`
    .overlay { position: fixed; inset: 0; background: rgba(0,0,0,.35); z-index: 50; }
    .panel { position: fixed; top: 0; right: 0; bottom: 0; width: min(560px, 100vw); background: var(--surface); z-index: 51; display: flex; flex-direction: column; box-shadow: var(--shadow); }
    header { display: flex; justify-content: space-between; align-items: center; padding: 16px 20px; border-bottom: 1px solid var(--border); }
    header h2 { margin: 0; }
    .controls { padding: 16px 20px; border-bottom: 1px solid var(--border); display: grid; gap: 4px; }
    .seg { display: flex; gap: 6px; margin-bottom: 12px; }
    .result { padding: 18px 20px; overflow: auto; flex: 1; display: grid; gap: 12px; align-content: start; }
    .ig-title { font-size: 20px; color: var(--accent); margin: 0; }
    .cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 10px; }
    .ig-card { border: 1px solid var(--border); border-radius: 12px; padding: 12px 14px; background: var(--surface-2); }
    .ig-card ul { margin: 0; padding-left: 18px; font-size: 14px; }
    .terms { display: grid; grid-template-columns: max-content 1fr; gap: 6px 14px; margin: 0; font-size: 14px; }
    .terms dt { font-weight: 700; } .terms dd { margin: 0; color: var(--text-2); }
    details { border: 1px solid var(--border); border-radius: 10px; padding: 8px 12px; }
    summary { cursor: pointer; font-weight: 600; }
    .raw { white-space: pre-wrap; background: var(--surface-2); padding: 10px; border-radius: 8px; max-height: 240px; overflow: auto; }
  `],
})
export class SummaryPanelComponent implements OnInit {
  private api = inject(ApiService);
  documents = input.required<string[]>();
  initial = input<string>('');
  closed = output<void>();

  doc = '';
  focus = '';
  mode: 'summary' | 'infographic' = 'infographic';
  loading = signal(false);
  error = signal<string | null>(null);
  result = signal<DocSummary | null>(null);

  ngOnInit() { this.doc = this.initial() || this.documents()[0] || ''; }

  async run() {
    this.loading.set(true);
    this.error.set(null);
    this.result.set(null);
    try {
      this.result.set(await this.api.summarize(this.doc, this.mode, this.focus));
    } catch (e) {
      this.error.set(errorMessage(e));
    } finally {
      this.loading.set(false);
    }
  }
}
