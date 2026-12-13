import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';
import { DecimalPipe } from '@angular/common';

export interface ChartDatum { label: string; value: number; }

const PALETTE = ['var(--c1)', 'var(--c2)', 'var(--c3)', 'var(--c4)', 'var(--c5)', 'var(--c6)', 'var(--c7)', 'var(--c8)'];

/** Small dependency-free chart: horizontal bars, a donut, or a line. */
@Component({
  selector: 'app-chart',
  imports: [DecimalPipe],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    @switch (type()) {
      @case ('pie') {
        <div class="donut">
          <svg viewBox="0 0 120 120" role="img" [attr.aria-label]="ariaLabel()">
            @for (s of slices(); track s.label) {
              <circle cx="60" cy="60" r="42" fill="none" [attr.stroke]="s.color" stroke-width="20"
                [attr.stroke-dasharray]="s.dash" [attr.stroke-dashoffset]="s.offset" transform="rotate(-90 60 60)">
                <title>{{ s.label }}: {{ s.value | number }}</title>
              </circle>
            }
          </svg>
          <ul class="legend">
            @for (s of slices(); track s.label) {
              <li><span class="sw" [style.background]="s.color"></span>{{ s.label }}
                <b>{{ s.value | number }}</b> <small>({{ s.pct | number: '1.0-0' }}%)</small></li>
            }
          </ul>
        </div>
      }
      @case ('line') {
        <svg class="line" viewBox="0 0 320 140" preserveAspectRatio="none" role="img" [attr.aria-label]="ariaLabel()">
          <polyline [attr.points]="linePoints()" fill="none" stroke="var(--accent)" stroke-width="2.5" vector-effect="non-scaling-stroke" />
        </svg>
        <div class="xlabels">
          @for (d of data(); track d.label) { <span>{{ d.label }}<b>{{ d.value | number }}</b></span> }
        </div>
      }
      @default {
        <div class="bars" role="img" [attr.aria-label]="ariaLabel()">
          @for (d of data(); track d.label) {
            <div class="row">
              <span class="lbl" [title]="d.label">{{ d.label }}</span>
              <span class="track"><span class="fill" [style.width.%]="(d.value / max()) * 100"></span></span>
              <span class="val">{{ d.value | number }}</span>
            </div>
          }
        </div>
      }
    }
  `,
  styles: [`
    :host { display: block; }
    .bars { display: grid; gap: 8px; }
    .row { display: grid; grid-template-columns: minmax(80px, 34%) 1fr auto; gap: 10px; align-items: center; font-size: 13px; }
    .lbl { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--text-2); }
    .track { height: 10px; background: var(--surface-3); border-radius: 99px; overflow: hidden; }
    .fill { display: block; height: 100%; background: var(--accent); border-radius: 99px; min-width: 2px; }
    .val { font-variant-numeric: tabular-nums; font-weight: 600; }
    .donut { display: flex; gap: 20px; align-items: center; flex-wrap: wrap; }
    .donut svg { width: 140px; height: 140px; flex: none; }
    .legend { list-style: none; margin: 0; padding: 0; display: grid; gap: 6px; font-size: 13px; }
    .legend b { margin-left: 4px; } .legend small { color: var(--text-3); }
    .sw { display: inline-block; width: 10px; height: 10px; border-radius: 3px; margin-right: 8px; }
    .line { width: 100%; height: 140px; background: var(--surface-2); border-radius: 8px; }
    .xlabels { display: flex; justify-content: space-between; gap: 6px; font-size: 12px; color: var(--text-3); margin-top: 6px; }
    .xlabels span { display: grid; text-align: center; } .xlabels b { color: var(--text); }
  `],
})
export class ChartComponent {
  data = input.required<ChartDatum[]>();
  type = input<'bar' | 'pie' | 'line'>('bar');

  max = computed(() => Math.max(1, ...this.data().map(d => Math.abs(d.value))));
  ariaLabel = computed(() => this.data().map(d => `${d.label}: ${d.value}`).join(', '));

  slices = computed(() => {
    const total = this.data().reduce((s, d) => s + Math.max(0, d.value), 0) || 1;
    const c = 2 * Math.PI * 42;
    let acc = 0;
    return this.data().map((d, i) => {
      const frac = Math.max(0, d.value) / total;
      const slice = { label: d.label, value: d.value, pct: frac * 100, color: PALETTE[i % PALETTE.length],
        dash: `${frac * c} ${c}`, offset: `${-acc * c}` };
      acc += frac;
      return slice;
    });
  });

  linePoints = computed(() => {
    const d = this.data();
    if (!d.length) return '';
    const vals = d.map(x => x.value);
    const lo = Math.min(...vals), hi = Math.max(...vals), span = hi - lo || 1;
    return d.map((x, i) => `${d.length === 1 ? 160 : (i / (d.length - 1)) * 300 + 10},${130 - ((x.value - lo) / span) * 110}`).join(' ');
  });
}
