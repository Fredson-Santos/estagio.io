import { describe, it, expect, vi, afterEach } from 'vitest';
import { fetchJob, fetchJobs, fetchPlatforms, getClientIp } from './api';

function req(headers: Record<string, string>) {
  return new Request('https://estagio.io/vagas', { headers });
}

describe('getClientIp', () => {
  it('prefere X-Real-Ip definido pelo proxy', () => {
    expect(getClientIp(req({ 'x-real-ip': '198.51.100.1', 'x-forwarded-for': '1.1.1.1, 2.2.2.2' }))).toBe('198.51.100.1');
  });

  it('usa o último salto do X-Forwarded-For (o primeiro é forjável pelo cliente)', () => {
    expect(getClientIp(req({ 'x-forwarded-for': '6.6.6.6, 198.51.100.2' }))).toBe('198.51.100.2');
  });

  it('retorna undefined sem cabeçalhos de proxy', () => {
    expect(getClientIp(req({}))).toBeUndefined();
    expect(getClientIp(req({ 'x-forwarded-for': ' , ' }))).toBeUndefined();
  });
});

describe('repasse do IP ao backend', () => {
  afterEach(() => vi.unstubAllGlobals());

  function stubFetch(body: unknown) {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status: 200 }));
    vi.stubGlobal('fetch', fetchMock);
    return fetchMock;
  }

  it('envia X-Forwarded-For quando há IP', async () => {
    const fetchMock = stubFetch({ items: [], total: 0, skip: 0, limit: 1 });
    await fetchJobs('/jobs?limit=1', '203.0.113.9');
    expect(fetchMock.mock.calls[0][1].headers['X-Forwarded-For']).toBe('203.0.113.9');
  });

  it('não envia X-Forwarded-For sem IP (chamadas internas, ex.: sitemap)', async () => {
    const fetchMock = stubFetch([]);
    await fetchPlatforms();
    expect(fetchMock.mock.calls[0][1].headers).not.toHaveProperty('X-Forwarded-For');
  });

  it('codifica o id da vaga na URL', async () => {
    const fetchMock = stubFetch({ id: 'x' });
    await fetchJob('a/../admin', '203.0.113.9');
    expect(fetchMock.mock.calls[0][0]).toContain('/api/v1/jobs/a%2F..%2Fadmin');
  });
});

describe('nova tentativa em falha de conexão', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('repete uma vez quando o backend fecha a conexão reaproveitada', async () => {
    const fetchMock = vi.fn()
      .mockRejectedValueOnce(new TypeError('fetch failed'))
      .mockResolvedValueOnce(new Response(JSON.stringify({ id: 'x' }), { status: 200 }));
    vi.stubGlobal('fetch', fetchMock);
    await expect(fetchJob('x')).resolves.toEqual({ id: 'x' });
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it('não repete em timeout', async () => {
    const timeout = Object.assign(new Error('timeout'), { name: 'TimeoutError' });
    const fetchMock = vi.fn().mockRejectedValue(timeout);
    vi.stubGlobal('fetch', fetchMock);
    await expect(fetchJob('x')).rejects.toThrow('timeout');
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});
