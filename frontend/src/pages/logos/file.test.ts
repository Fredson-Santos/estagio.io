import { describe, it, expect, vi, afterEach } from 'vitest';
import { GET } from './[file]';

const HASH = 'a'.repeat(32);

function call(file: string) {
  return GET({ params: { file }, request: new Request(`http://localhost/logos/${file}`) } as never) as Promise<Response>;
}

afterEach(() => vi.unstubAllGlobals());

describe('GET /logos/[file]', () => {
  it('repassa o logo do backend com cache permanente', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(new Uint8Array([1, 2, 3]), { headers: { 'content-type': 'image/png' } }));
    vi.stubGlobal('fetch', fetchMock);
    const res = await call(`${HASH}.png`);

    expect(res.status).toBe(200);
    expect(res.headers.get('content-type')).toBe('image/png');
    expect(res.headers.get('cache-control')).toContain('immutable');
    expect(new Uint8Array(await res.arrayBuffer())).toEqual(new Uint8Array([1, 2, 3]));
    expect(fetchMock.mock.calls[0][0]).toMatch(new RegExp(`/api/v1/logos/${HASH}\.png$`));
  });

  it('recusa nomes fora do padrão sem chamar o backend', async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal('fetch', fetchMock);
    for (const file of ['../etc.png', `${HASH}.svg`, 'logo.png']) {
      expect((await call(file)).status).toBe(404);
    }
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('devolve 404 quando o logo não existe', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(null, { status: 404 })));
    expect((await call(`${HASH}.jpg`)).status).toBe(404);
  });
});
