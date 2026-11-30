import { describe, it, expect, vi, beforeEach } from 'vitest';
import { buildSitemapEntries, GET } from './sitemap.xml';

vi.mock('../lib/api', () => ({
  fetchSitemapJobs: vi.fn(),
  fetchFacets: vi.fn(() => Promise.resolve([])),
  fetchCourseFacets: vi.fn(() => Promise.resolve([])),
  fetchCompanies: vi.fn(() => Promise.resolve([])),
}));

import { fetchCompanies, fetchFacets, fetchSitemapJobs } from '../lib/api';
const mockFetchCompanies = vi.mocked(fetchCompanies);
const mockFetchJobs = vi.mocked(fetchSitemapJobs);
const mockFetchFacets = vi.mocked(fetchFacets);

function createMockContext(): Parameters<typeof GET>[0] {
  return {
    url: new URL('https://estagio.io/sitemap.xml'),
    request: new Request('https://estagio.io/sitemap.xml'),
  } as Parameters<typeof GET>[0];
}

beforeEach(() => {
  vi.clearAllMocks();
  mockFetchJobs.mockResolvedValue([]);
});

describe('sitemap.xml', () => {
  it('retorna XML com status 200, namespace e cache de 1h', async () => {
    const response = await GET(createMockContext());
    const body = await response.text();
    expect(response.status).toBe(200);
    expect(response.headers.get('Content-Type')).toBe('application/xml; charset=utf-8');
    expect(response.headers.get('Cache-Control')).toBe('public, max-age=3600');
    expect(body).toContain('<?xml version="1.0" encoding="UTF-8"?>');
    expect(body).toContain('xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"');
  });

  it('inclui URLs estáticas: /, /vagas, /sobre', async () => {
    const joined = (await buildSitemapEntries()).join('\n');
    expect(joined).toContain('https://estagio.io/');
    expect(joined).toContain('https://estagio.io/vagas');
    expect(joined).toContain('https://estagio.io/sobre');
  });

  it('inclui todas as vagas ativas com uma requisição só', async () => {
    mockFetchJobs.mockResolvedValue(
      Array.from({ length: 4500 }, (_, i) => ({ id: `job-${i}`, posted_at: i === 0 ? '2026-08-01T00:00:00Z' : null })),
    );
    const entries = await buildSitemapEntries();
    expect(mockFetchJobs).toHaveBeenCalledTimes(1);
    expect(entries).toHaveLength(3 + 4500);
    const joined = entries.join('\n');
    expect(joined).toContain('https://estagio.io/vagas/job-0');
    expect(joined).toContain('https://estagio.io/vagas/job-4499');
    expect(joined).toContain('<lastmod>2026-08-01</lastmod>');
  });

  it('retorna apenas URLs estáticas quando backend está offline (fallback)', async () => {
    mockFetchJobs.mockRejectedValue(new Error('Network error'));
    vi.spyOn(console, 'error').mockImplementation(() => {});

    const entries = await buildSitemapEntries();
    expect(entries).toHaveLength(3);
    expect(entries.join('\n')).not.toContain('/vagas/');
  });

  it('escapa caracteres especiais em XML', async () => {
    mockFetchJobs.mockResolvedValue([{ id: 'test&id', posted_at: null }]);
    const joined = (await buildSitemapEntries()).join('\n');
    expect(joined).toContain('test&amp;id');
    expect(joined).not.toContain('test&id');
  });

  it('inclui as landing pages com vagas suficientes', async () => {
    mockFetchFacets.mockResolvedValueOnce([
      { area: 'TI_SOFTWARE', location: 'São Paulo, SP', modality: 'HYBRID', count: 8 },
      { area: 'DIREITO', location: 'Recife, PE', modality: 'ONSITE', count: 2 },
    ]);
    const xml = (await buildSitemapEntries()).join('\n');
    expect(xml).toContain('<loc>https://estagio.io/estagio</loc>');
    expect(xml).toContain('<loc>https://estagio.io/estagio/ti</loc>');
    expect(xml).toContain('<loc>https://estagio.io/estagio/sao-paulo-sp</loc>');
    expect(xml).toContain('<loc>https://estagio.io/estagio/ti/sao-paulo-sp</loc>');
    expect(xml).not.toContain('/estagio/direito');
    expect(xml).not.toContain('recife');
  });

  it('inclui o índice e as páginas de empresas com 2+ vagas', async () => {
    mockFetchCompanies.mockResolvedValueOnce([
      { company: 'PIRELLI PNEUS LTDA', count: 4 },
      { company: 'ACME', count: 1 },
    ]);
    const xml = (await buildSitemapEntries()).join('\n');
    expect(xml).toContain('<loc>https://estagio.io/empresa</loc>');
    expect(xml).toContain('<loc>https://estagio.io/empresa/pirelli-pneus</loc>');
    expect(xml).not.toContain('/empresa/acme');
  });
});
