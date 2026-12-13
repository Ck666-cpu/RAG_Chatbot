import { ApiError } from './api.service';
import { StreamFailure, isRefusal, isTransportFailure } from './chat-rules';

describe('chat rules', () => {
  it('recognises refusals in English, Malay and Chinese', () => {
    expect(isRefusal('No relevant information found. Please contact admin to update documents database.')).toBeTrue();
    expect(isRefusal('This chatbot answers questions about Kuala Lumpur only. Please ask…')).toBeTrue();
    expect(isRefusal('Tiada maklumat berkaitan ditemui. Sila hubungi admin…')).toBeTrue();
    expect(isRefusal('未找到相关信息。请联系管理员更新文档数据库。')).toBeTrue();
    expect(isRefusal('Under Clause 7.1 the notice period is two months.')).toBeFalse();
    expect(isRefusal(null)).toBeFalse();
  });

  it('retries without streaming only for transport problems', () => {
    expect(isTransportFailure(new ApiError(502, 'Bad gateway'))).toBeTrue();
    expect(isTransportFailure(new ApiError(0, 'offline'))).toBeTrue();
    expect(isTransportFailure(new TypeError('Failed to fetch'))).toBeTrue();
    expect(isTransportFailure(new StreamFailure('cut off', true))).toBeTrue();
    expect(isTransportFailure(new ApiError(403, 'no access'))).toBeFalse();
    expect(isTransportFailure(new ApiError(404, 'session not found'))).toBeFalse();
    expect(isTransportFailure(new StreamFailure('Generation failed', false))).toBeFalse();
    expect(isTransportFailure(new Error('other'))).toBeFalse();
  });
});
