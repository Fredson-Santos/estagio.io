import { describe, it, expect, vi, beforeEach } from 'vitest';
import { experimental_AstroContainer as AstroContainer } from 'astro/container';
import ListingPage from './index.astro';

vi.mock('../../lib/api', () => ({
  fetchJobs: vi.fn(),
  fetchPlatforms: vi.fn(() => Promise.resolve([])),
  getClientIp: vi.fn(() => '203.0.113.7'),
}));

import { fetchJobs } from '../../lib/api';
const mockJobs = vi.mocked(fetchJobs);

async function render(search: string, total = 50) {
  mockJobs.mockResolvedValue({ items: [], total, skip: 0, limit: 21 } as never);
  const container = await AstroContainer.create();
  const response = await container.renderToResponse(ListingPage, {
    request: new Request(`https://estagio.io/vagas${search}`),
  });
  const query = new URLSearchParams((mockJobs.mock.calls[0]?.[0] ?? '').split('?')[1]);
  return { response, html: await response.text(), query };
}

beforeEach(() => vi.clearAllMocks());

describe('/vagas', () => {
  it('ordena no backend (lista inteira, não só a página)', async () => {
    const { query, html } = await render('?sort=company&page=2');
    expect(query.get('sort')).toBe('company');
    expect(query.get('skip')).toBe('21');
    expect(html).toMatch(/<input type="hidden" name="sort" value="company"/);
  });

  it('não repassa valores inválidos (o backend responderia 422)', async () => {
    const { query, response } = await render('?sort=salario&modality=QUALQUER&area=XYZ&type=PART_TIME');
    expect(response.status).toBe(200);
    expect(query.has('sort')).toBe(false);
    expect(query.has('modality')).toBe(false);
    expect(query.has('area')).toBe(false);
    expect(query.has('type')).toBe(false);
  });

  it.each(['abc', '-3', '0'])('page=%s vira a primeira página', async (page) => {
    const { query, response } = await render(`?page=${page}`);
    expect(query.get('skip')).toBe('0');
    expect(response.status).toBe(200);
  });

  it('página além do fim responde 404 com noindex', async () => {
    const { response, html } = await render('?page=9', 50);
    expect(response.status).toBe(404);
    expect(html).toContain('content="noindex, follow"');
  });

  it('não mostra mais o filtro de tipo, que o backend ignorava', async () => {
    const { html } = await render('');
    expect(html).not.toContain('select-type');
  });
});
