import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { DecimalPipe } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ApiService, errorMessage } from '../../core/api.service';
import { FeedbackSummary, RbacMetrics } from '../../core/models';
import { ChartComponent } from '../../shared/chart.component';
import { IconComponent } from '../../shared/icon.component';

@Component({
  selector: 'app-metrics',
  imports: [DecimalPipe, FormsModule, ChartComponent, IconComponent],
  template: `
    <div class="page">
      <div class="page-head">
        <div><h1>Metrics</h1><p>Answer quality from user feedback, and every access-control decision made by Casbin.</p></div>
        <button class="btn" (click)="load()"><app-icon name="refresh" [size]="16" /> Refresh</button>
      </div>
      @if (error()) { <div class="alert error">{{ error() }}</div> }

      <h2>Answer feedback</h2>
      <div class="kpis section">
        <div class="card kpi"><div class="n">{{ fb()?.total ?? 0 }}</div><div class="l">Rated answers</div></div>
        <div class="card kpi"><div class="n ok">{{ fb()?.helpful ?? 0 }}</div><div class="l">Helpful
          @if (fb()?.helpful_rate != null) { · {{ fb()!.helpful_rate! * 100 | number: '1.0-0' }}% }</div></div>
        <div class="card kpi"><div class="n bad">{{ fb()?.not_helpful ?? 0 }}</div><div class="l">Not helpful</div></div>
      </div>
      @if (fb()?.recent_negative?.length) {
        <div class="card section">
          <h3>Recent answers rated not helpful</h3>
          <div class="table-wrap"><table class="table">
            <thead><tr><th>When</th><th>User</th><th>Answer</th></tr></thead>
            <tbody>@for (n of fb()!.recent_negative; track n.message_id) {
              <tr><td class="muted nowrap">{{ n.created_at.slice(0, 16).replace('T', ' ') }}</td><td>{{ n.username }}</td><td class="clip">{{ n.content }}</td></tr>
            }</tbody>
          </table></div>
        </div>
      }

      <h2>Access control</h2>
      <div class="kpis section">
        <div class="card kpi"><div class="n">{{ total() | number }}</div><div class="l">Authorisation checks</div></div>
        <div class="card kpi"><div class="n ok">{{ m()?.total_allowed ?? 0 | number }}</div><div class="l">Allowed</div></div>
        <div class="card kpi"><div class="n bad">{{ m()?.total_denied ?? 0 | number }}</div><div class="l">Blocked · {{ denyRate() | number: '1.1-1' }}% of requests</div></div>
      </div>
      <div class="two section">
        <div class="card"><h3>Requests by role</h3>
          @if (roleData().length) { <app-chart [data]="roleData()" type="pie" /> } @else { <p class="muted">No data yet.</p> }</div>
        <div class="card"><h3>Blocked requests by day</h3>
          @if (deniedByDay().length) { <app-chart [data]="deniedByDay()" type="bar" /> } @else { <p class="muted">Nothing blocked yet.</p> }</div>
      </div>
      <div class="two section">
        <div class="card">
          <h3>Recent blocked requests</h3>
          @if (m()?.recent_denials?.length) {
            <div class="table-wrap"><table class="table">
              <thead><tr><th>User</th><th>Request</th></tr></thead>
              <tbody>@for (d of m()!.recent_denials; track $index) {
                <tr><td>{{ d.username }} <span class="badge" [class]="d.role">{{ d.role }}</span></td><td><code>{{ d.method }} {{ d.endpoint }}</code></td></tr>
              }</tbody>
            </table></div>
          } @else { <p class="muted">None.</p> }
        </div>
        <form class="card" (ngSubmit)="simulate()">
          <h3>Try a policy decision</h3>
          <p class="hint">Asks Casbin whether a role may call an endpoint, without calling it.</p>
          <div class="sim">
            <select class="input" name="r" [(ngModel)]="simRole"><option>staff</option><option>admin</option><option>master</option></select>
            <select class="input" name="m" [(ngModel)]="simMethod"><option>GET</option><option>POST</option><option>PUT</option><option>DELETE</option></select>
          </div>
          <div class="field"><input class="input mono" name="e" [(ngModel)]="simEndpoint" aria-label="Endpoint" /></div>
          <button class="btn primary" type="submit">Check</button>
          @if (simResult(); as r) {
            <div class="alert" [class.info]="r.allowed" [class.error]="!r.allowed" style="margin-top:12px">
              <strong>{{ r.allowed ? 'Allowed' : 'Denied' }}</strong> — {{ r.detail }}</div>
          }
        </form>
      </div>
    </div>
  `,
  styles: [`
    h2 { margin-top: 8px; }
    .section { margin-bottom: 24px; }
    .n.ok { color: var(--ok); } .n.bad { color: var(--danger); }
    .two { display: grid; gap: 16px; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); }
    .clip { max-width: 520px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .nowrap { white-space: nowrap; }
    .sim { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-bottom: 10px; }
  `],
})
export class MetricsComponent implements OnInit {
  private api = inject(ApiService);
  m = signal<RbacMetrics | null>(null);
  fb = signal<FeedbackSummary | null>(null);
  error = signal<string | null>(null);
  simRole = 'staff';
  simMethod = 'GET';
  simEndpoint = '/crag/documents';
  simResult = signal<{ allowed: boolean; detail: string } | null>(null);

  total = computed(() => (this.m()?.total_allowed ?? 0) + (this.m()?.total_denied ?? 0));
  denyRate = computed(() => (this.total() ? ((this.m()?.total_denied ?? 0) / this.total()) * 100 : 0));
  roleData = computed(() => Object.entries(this.m()?.role_distribution ?? {}).map(([label, value]) => ({ label, value })));
  deniedByDay = computed(() => (this.m()?.trend_data ?? [])
    .filter(t => t.action === 'DENIED').map(t => ({ label: t.date, value: t.count })).reverse());

  async ngOnInit() { await this.load(); }

  async load() {
    this.error.set(null);
    const [m, fb] = await Promise.allSettled([this.api.rbacMetrics(), this.api.feedbackSummary()]);
    if (m.status === 'fulfilled') this.m.set(m.value); else this.error.set(errorMessage(m.reason));
    if (fb.status === 'fulfilled') this.fb.set(fb.value);
  }

  async simulate() {
    try {
      this.simResult.set(await this.api.simulate(this.simRole, this.simEndpoint.trim(), this.simMethod));
      this.load();
    } catch (e) { this.simResult.set({ allowed: false, detail: errorMessage(e) }); }
  }
}
