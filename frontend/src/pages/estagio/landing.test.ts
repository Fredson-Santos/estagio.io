import { describe, it, expect, vi, beforeEach } from 'vitest';
import { experimental_AstroContainer as AstroContainer } from 'astro/container';
import LandingPage from './[...slug].astro';

vi.mock('../../lib/api', () => ({
  fetchFacets: vi.fn(),
  fetchCourseFacets: vi.fn(() => Promise.resolve([])),
  fetchJobs: vi.fn(),
  getClientIp: vi.fn(() => '203.0.113.7'),
}));

import { fetchCourseFacets, fetchFacets, fetchJobs } from '../../lib/api';
const mockCourses = vi.mocked(fetchCourseFacets);
const mockFacets = vi.mocked(fetchFacets);
const mockJobs = vi.mocked(fetchJobs);

const FACETS = [
  { area: 'TI_SOFTWARE', location: 'São Paulo, SP', modality: 'HYBRID', count: 30 },
  { area: 'TI_SOFTWARE', location: 'Campinas, SP', modality: 'ONSITE', count: 6 },
  { area: 'TI_SOFTWARE', location: 'Remoto', modality: 'REMOTE', count: 7 },
  { area: 'DIREITO', location: 'São Paulo, SP', modality: 'ONSITE', count: 9 },
  { area: 'DIREITO', location: 'Recife, PE', modality: 'ONSITE', count: 2 },
];

const JOB = {
  id: 'job-1',
  title: 'Estágio em Desenvolvimento',
  company: 'Tech Start',
  location: 'São Paulo, SP',
  modality: 'HYBRID',
  area: 'TI_SOFTWARE',
  description: 'x',
  salary: null,
  company_logo: null,
  source_url: 'https://gupy.io/1',
  posted_at: '2026-11-28T10:00:00Z',
  is_new: true,
  is_active: true,
};

async function render(path: string, total = 30) {
  mockFacets.mockResolvedValue(FACETS as never);
  mockJobs.mockResolvedValue({ items: total ? [JOB] : [], total, skip: 0, limit: 20 } as never);
  const url = new URL(`https://estagio.io${path}`);
  const slug = url.pathname.replace(/^\/estagio\/?/, '') || undefined;
  const container = await AstroContainer.create();
  const response = await container.renderToResponse(LandingPage, {
    params: { slug },
    request: new Request(url),
  });
  return { response, html: await response.text() };
}

beforeEach(() => vi.clearAllMocks());

describe('Landing pages /estagio', () => {
  it('área + cidade: título com contagem, filtro certo e links relacionados', async () => {
    const { response, html } = await render('/estagio/ti/sao-paulo-sp');

    expect(response.status).toBe(200);
    expect(html).toContain('<title>Estágio em TI em São Paulo: 30 vagas abertas | estagio.io</title>');
    expect(html).toMatch(/<h1[^>]*>Estágio em TI em São Paulo<\/h1>/);
    const query = mockJobs.mock.calls[0][0];
    expect(query).toContain('area=TI_SOFTWARE');
    expect(query).toContain('location=S%C3%A3o+Paulo%2C+SP');
    expect(html).toContain('href="/vagas/estagio-em-desenvolvimento-tech-start-job-1"');
    expect(html).toContain('href="/estagio/ti/campinas-sp"');
    expect(html).toContain('href="/estagio/ti/remoto"');
    expect(html).toContain('href="/estagio/direito/sao-paulo-sp"');
    expect(html).toContain('"@type":"BreadcrumbList"');
    expect(html).not.toContain('name="robots"');
    expect(html).not.toContain('Material+Symbols');
  });

  it('área remota filtra por modalidade e não mostra os filtros de modalidade', async () => {
    const { html } = await render('/estagio/ti/remoto');
    expect(mockJobs.mock.calls[0][0]).toContain('modality=REMOTE');
    expect(html).toMatch(/<h1[^>]*>Estágio remoto em TI<\/h1>/);
    expect(html).not.toContain('aria-label="Filtrar por modalidade"');
  });

  it('cidade lista as áreas da cidade', async () => {
    const { html } = await render('/estagio/sao-paulo-sp');
    expect(html).toMatch(/<h1[^>]*>Vagas de estágio em São Paulo, SP<\/h1>/);
    expect(mockJobs.mock.calls[0][0]).not.toContain('area=');
    expect(html).toContain('href="/estagio/ti/sao-paulo-sp"');
    expect(html).toContain('href="/estagio/campinas-sp"');
  });

  it('filtro de modalidade e paginação', async () => {
    const { html } = await render('/estagio/ti?modalidade=hybrid&page=2', 45);
    const query = mockJobs.mock.calls[0][0];
    expect(query).toContain('modality=HYBRID');
    expect(query).toContain('skip=20');
    expect(html).toContain('Página 2 de 3');
    expect(html).toContain('href="/estagio/ti?modalidade=HYBRID"');
    expect(html).toContain('href="/estagio/ti?modalidade=HYBRID&amp;page=3"');
    expect(html).toContain('<title>Vagas de estágio em TI: 45 vagas abertas - página 2 | estagio.io</title>');
  });

  it('curso filtra por course e usa texto de curso', async () => {
    mockCourses.mockResolvedValueOnce([
      { course: 'pedagogia', name: 'Pedagogia', location: 'São Paulo, SP', modality: 'ONSITE', count: 12 },
    ] as never);
    const { response, html } = await render('/estagio/pedagogia/sao-paulo-sp', 12);

    expect(response.status).toBe(200);
    const query = mockJobs.mock.calls[0][0];
    expect(query).toContain('course=pedagogia');
    expect(query).not.toContain('area=');
    expect(html).toMatch(/<h1[^>]*>Estágio em Pedagogia em São Paulo<\/h1>/);
    expect(html).toContain('para estudantes de Pedagogia');
    expect(html).toContain('href="/estagio/pedagogia"');
  });

  it('hub lista áreas e cidades sem buscar vagas', async () => {
    const { response, html } = await render('/estagio');
    expect(response.status).toBe(200);
    expect(mockJobs).not.toHaveBeenCalled();
    expect(html).toContain('href="/estagio/ti"');
    expect(html).toContain('href="/estagio/direito"');
    expect(html).toContain('href="/estagio/sao-paulo-sp"');
    expect(html).toContain('href="/estagio/remoto"');
    expect(html).not.toContain('href="/estagio/recife-pe"');
  });

  it.each(['/estagio/recife-pe', '/estagio/direito/remoto', '/estagio/outros', '/estagio/ti/sao-paulo-sp/x'])(
    '%s responde 404 com noindex',
    async (path) => {
      const { response, html } = await render(path);
      expect(response.status).toBe(404);
      expect(html).toContain('content="noindex, follow"');
      expect(mockJobs).not.toHaveBeenCalled();
    },
  );

  it('página além do fim responde 404', async () => {
    const { response } = await render('/estagio/ti?page=9', 30);
    expect(response.status).toBe(404);
  });

  it('backend fora responde 503', async () => {
    mockFacets.mockRejectedValue(new Error('Backend 500'));
    vi.spyOn(console, 'error').mockImplementation(() => {});
    const container = await AstroContainer.create();
    const response = await container.renderToResponse(LandingPage, {
      params: { slug: 'ti' },
      request: new Request('https://estagio.io/estagio/ti'),
    });
    expect(response.status).toBe(503);
    expect(response.headers.get('Retry-After')).toBe('120');
  });
});
