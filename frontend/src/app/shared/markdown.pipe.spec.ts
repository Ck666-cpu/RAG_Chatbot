import { TestBed } from '@angular/core/testing';
import { DomSanitizer } from '@angular/platform-browser';
import { MarkdownPipe } from './markdown.pipe';

describe('MarkdownPipe', () => {
  let pipe: MarkdownPipe;
  const html = (md: string) => {
    const safe = pipe.transform(md) as unknown as { changingThisBreaksApplicationSecurity: string };
    return safe.changingThisBreaksApplicationSecurity;
  };

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [MarkdownPipe] });
    pipe = TestBed.runInInjectionContext(() => new MarkdownPipe());
    expect(TestBed.inject(DomSanitizer)).toBeTruthy();
  });

  it('renders Markdown', () => {
    const out = html('Under **Clause 7.1**:\n\n- 2 months notice\n- deposit kept');
    expect(out).toContain('<strong>Clause 7.1</strong>');
    expect(out.match(/<li>/g)?.length).toBe(2);
  });

  it('removes scripts and event handlers from model output', () => {
    const out = html('<script>alert(1)</script><img src=x onerror="alert(2)">');
    expect(out).not.toContain('<script');
    expect(out).not.toContain('onerror');
  });

  it('never produces a javascript: link', () => {
    const out = html('[click me](javascript:alert(3)) and <a href="javascript:alert(4)">raw</a>');
    const doc = new DOMParser().parseFromString(out, 'text/html');
    const hrefs = Array.from(doc.querySelectorAll('a')).map(a => a.getAttribute('href') ?? '');
    expect(hrefs.some(h => h.toLowerCase().startsWith('javascript:'))).toBeFalse();
  });

  it('handles empty input', () => {
    expect(html('')).toBe('');
  });
});
