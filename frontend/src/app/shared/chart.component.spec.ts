import { ComponentFixture, TestBed } from '@angular/core/testing';
import { ChartComponent } from './chart.component';

describe('ChartComponent', () => {
  let fixture: ComponentFixture<ChartComponent>;
  const make = (data: { label: string; value: number }[], type: 'bar' | 'pie' | 'line') => {
    fixture = TestBed.createComponent(ChartComponent);
    fixture.componentRef.setInput('data', data);
    fixture.componentRef.setInput('type', type);
    fixture.detectChanges();
    return fixture.componentInstance;
  };

  it('pie slices add up to 100%', () => {
    const c = make([{ label: 'Rent', value: 3500 }, { label: 'Deposit', value: 7000 }, { label: 'Utility', value: 1750 }], 'pie');
    const total = c.slices().reduce((s, x) => s + x.pct, 0);
    expect(total).toBeCloseTo(100, 6);
    expect(fixture.nativeElement.querySelectorAll('circle').length).toBe(3);
  });

  it('bar widths are relative to the largest value', () => {
    make([{ label: 'A', value: 50 }, { label: 'B', value: 100 }], 'bar');
    const fills = Array.from(fixture.nativeElement.querySelectorAll('.fill')) as HTMLElement[];
    expect(fills.map(f => f.style.width)).toEqual(['50%', '100%']);
  });

  it('describes the data for screen readers', () => {
    make([{ label: 'A', value: 1 }], 'line');
    expect(fixture.nativeElement.querySelector('[role="img"]').getAttribute('aria-label')).toBe('A: 1');
  });
});
