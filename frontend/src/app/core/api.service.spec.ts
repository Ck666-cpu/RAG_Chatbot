import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting } from '@angular/common/http/testing';
import { ApiError, ApiService } from './api.service';
import { StreamEvent } from './models';

function streamResponse(chunks: string[], status = 200): Response {
  const enc = new TextEncoder();
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      chunks.forEach(c => controller.enqueue(enc.encode(c)));
      controller.close();
    },
  });
  return new Response(body, { status, headers: { 'Content-Type': 'text/event-stream' } });
}

describe('ApiService.queryStream', () => {
  let api: ApiService;
  const body = { question: 'q', session_id: null, file_filter: null };

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [provideHttpClient(), provideHttpClientTesting()] });
    api = TestBed.inject(ApiService);
  });

  async function collect(): Promise<StreamEvent[]> {
    const out: StreamEvent[] = [];
    for await (const ev of api.queryStream(body, 'tok', new AbortController().signal)) out.push(ev);
    return out;
  }

  it('parses SSE events even when frames are split across network chunks', async () => {
    spyOn(window, 'fetch').and.resolveTo(streamResponse([
      ': connected\n\ndata: {"type":"status","stage":"started","message":"Thinking..."}\n\nda',
      'ta: {"type":"delta","text":"Two "}\n\ndata: {"type":"delta","text":"months"}\n\n',
      'data: {"type":"final","session_id":7,"message_id":9,"answer":"Two months","sources":[],"evidence":[],"confidence":0.9}\n\n',
    ]));
    const events = await collect();
    expect(events.map(e => e.type)).toEqual(['status', 'delta', 'delta', 'final']);
    expect(events.filter(e => e.type === 'delta').map(e => (e as { text: string }).text).join('')).toBe('Two months');

    const [url, init] = (window.fetch as jasmine.Spy).calls.mostRecent().args;
    expect(url).toBe('/api/crag/query_stream');
    expect((init.headers as Record<string, string>)['Authorization']).toBe('Bearer tok');
  });

  it('turns an error response into ApiError with the server detail', async () => {
    spyOn(window, 'fetch').and.resolveTo(new Response(JSON.stringify({ detail: 'You do not have access to this document.' }), { status: 403 }));
    await expectAsync(collect()).toBeRejectedWith(jasmine.objectContaining({ status: 403, message: 'You do not have access to this document.' }));
    try { await collect(); } catch (e) { expect(e instanceof ApiError).toBeTrue(); }
  });
});
