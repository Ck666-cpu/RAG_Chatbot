import { Component, OnInit, inject, signal } from '@angular/core';
import { ApiService, errorMessage } from '../../core/api.service';
import { SystemLog } from '../../core/models';
import { IconComponent } from '../../shared/icon.component';
import { ToastService } from '../../shared/toast.service';

@Component({
  selector: 'app-logs',
  imports: [IconComponent],
  template: `
    <div class="page">
      <div class="page-head">
        <div><h1>System logs</h1><p>Unhandled server errors, newest first.</p></div>
        <div class="row-actions">
          <button class="btn" (click)="load()"><app-icon name="refresh" [size]="16" /> Refresh</button>
          <button class="btn danger" (click)="clear()" [disabled]="!logs().length"><app-icon name="trash" [size]="16" /> Clear</button>
        </div>
      </div>
      @if (loading()) { <div class="empty"><span class="spinner"></span></div> }
      @else if (!logs().length) { <div class="card empty">No errors logged. 🎉</div> }
      @else {
        <div class="grid">
          @for (l of logs(); track l.id) {
            <details class="card log">
              <summary>
                <span class="badge bad">{{ l.level }}</span>
                <code>{{ l.endpoint || '—' }}</code>
                <span class="msg">{{ l.error_message }}</span>
                <span class="muted when">{{ l.timestamp }}{{ l.username ? ' · ' + l.username : '' }}</span>
              </summary>
              @if (l.request_payload) { <h3>Request</h3><pre>{{ l.request_payload }}</pre> }
              @if (l.traceback) { <h3>Traceback</h3><pre>{{ l.traceback }}</pre> }
            </details>
          }
        </div>
      }
    </div>
  `,
  styles: [`
    .log { padding: 12px 16px; }
    summary { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; cursor: pointer; }
    .msg { flex: 1; min-width: 200px; font-weight: 600; }
    .when { font-size: 13px; }
    pre { white-space: pre-wrap; background: var(--surface-2); padding: 12px; border-radius: 8px; max-height: 320px; overflow: auto; }
    h3 { margin-top: 12px; }
  `],
})
export class LogsComponent implements OnInit {
  private api = inject(ApiService);
  private toast = inject(ToastService);
  logs = signal<SystemLog[]>([]);
  loading = signal(true);

  async ngOnInit() { await this.load(); }

  async load() {
    this.loading.set(true);
    try { this.logs.set(await this.api.logs()); } catch (e) { this.toast.error(errorMessage(e)); } finally { this.loading.set(false); }
  }

  async clear() {
    if (!confirm('Delete all system logs?')) return;
    try { await this.api.clearLogs(); this.logs.set([]); } catch (e) { this.toast.error(errorMessage(e)); }
  }
}
