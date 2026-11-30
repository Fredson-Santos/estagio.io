import { describe, it, expect, vi, beforeEach } from 'vitest';
import { experimental_AstroContainer as AstroContainer } from 'astro/container';
import CompanyPage from './[slug].astro';
import CompanyIndex from './index.astro';

vi.mock('../../lib/api', () => ({
  fetchCompanies: vi.fn(),
  fetchFacets: vi.fn(),
  fetchJobs: vi.fn(),
  getClientIp: vi.fn(() => '203.0.113.7'),
}));

import { fetchCompanies, fetchFacets, fetchJobs } from '../../lib/api';
const mockCompanies = vi.mocked(fetchCompanies);
const mockFacets = vi.mocked(fetchFacets);
const mockJobs = vi.mocked(fetchJobs);

const COMPANIES = [
  { company: 'PIRELLI PNEUS LTDA', count: 6 },
  { company: 'Pirelli Pneus', count: 1 },
  { company: 'Banco do Brasil S.A.', count: 3 },
  { company: 'ACME', count: 1 },
];

const JOB = {
  id: '16759109-5fba-4c84-8263-e6dd04585539',
  title: 'Estágio em Engenharia',
  company: 'PIRELLI PNEUS LTDA',
  location: 'Campinas, SP',
  modality: 'ONSITE',
  area: 'ENGENHARIA_OUTRAS',
  description: 'x',
  salary: null,
  company_logo: null,
  source_url: 'https://pirelli.gupy.io/jobs/1',
  source_name: 'Gupy',
  posted_at: '2026-11-28T10:00:00Z',
  is_new: true,
  is_active: true,
};

async function render(slug: string, search = '', total = 7) {
  mockCompanies.mockResolvedValue(COMPANIES as never);
  mockFacets.mockResolvedValue([{ area: 'OUTROS', location: 'Campinas, SP', modality: 'ONSITE', count: 9 }] as never);
  mockJobs.mockResolvedValue({ items: [JOB], total, skip: 0, limit: 20 } as never);
  const container = await AstroContainer.create();
  const response = await container.renderToResponse(CompanyPage, {
    params: { slug },
    request: new Request(`https://estagio.io/empresa/${slug}${search}`),
  });
  return { response, html: await response.text() };
}

beforeEach(() => vi.clearAllMocks());

describe('/empresa/[slug]', () => {
  it('lista as vagas de todas as grafias da empresa', async () => {
    const { response, html } = await render('pirelli-pneus');

    expect(response.status).toBe(200);
    expect(html).toContain('<title>Pirelli Pneus: 7 vagas de estágio abertas | estagio.io</title>');
    expect(html).toMatch(/<h1[^>]*>\s*Pirelli Pneus: vagas de estágio\s*<\/h1>/);
    const query = new URLSearchParams(mockJobs.mock.calls[0][0].split('?')[1]);
    expect(query.getAll('company')).toEqual(['PIRELLI PNEUS LTDA', 'Pirelli Pneus']);
    expect(html).toContain(`href="/vagas/estagio-em-engenharia-pirelli-pneus-ltda-${JOB.id}"`);
    expect(html).toContain('href="/estagio/campinas-sp"');
    expect(html).toContain('"@type":"BreadcrumbList"');
    expect(html).not.toContain('name="robots"');
  });

  it('pagina de 20 em 20', async () => {
    const { html } = await render('pirelli-pneus', '?page=2', 45);
    expect(mockJobs.mock.calls[0][0]).toContain('skip=20');
    expect(html).toContain('Página 2 de 3');
    expect(html).toContain('href="/empresa/pirelli-pneus?page=3"');
  });

  it.each(['acme', 'empresa-inexistente'])('%s responde 404 com noindex', async (slug) => {
    const { response, html } = await render(slug);
    expect(response.status).toBe(404);
    expect(html).toContain('content="noindex, follow"');
    expect(mockJobs).not.toHaveBeenCalled();
  });

  it('página além do fim responde 404', async () => {
    const { response } = await render('pirelli-pneus', '?page=5', 7);
    expect(response.status).toBe(404);
  });
});

describe('/empresa', () => {
  it('lista as empresas com página, em ordem alfabética', async () => {
    mockCompanies.mockResolvedValue(COMPANIES as never);
    const container = await AstroContainer.create();
    const html = await container.renderToString(CompanyIndex, { request: new Request('https://estagio.io/empresa') });

    expect(html).toContain('href="/empresa/pirelli-pneus"');
    expect(html).toContain('href="/empresa/banco-do-brasil"');
    expect(html).not.toContain('href="/empresa/acme"');
    expect(html.indexOf('Banco do Brasil')).toBeLessThan(html.indexOf('Pirelli Pneus'));
  });
});
