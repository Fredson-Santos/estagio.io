import type { APIRoute } from 'astro';
import { fetchCompanies, fetchCourseFacets, fetchFacets, fetchSitemapJobs, type SitemapJob } from '../lib/api';
import { buildCompanyIndex, companyPath } from '../lib/companies';
import { allLandingPaths, buildLandingIndex } from '../lib/landing';
import { jobPath } from '../lib/jobUrl';

const SITE_URL = 'https://estagio.io';
const STATIC_PAGES = [
  { path: '/', priority: '1.0', changefreq: 'daily' },
  { path: '/vagas', priority: '0.9', changefreq: 'hourly' },
  { path: '/sobre', priority: '0.5', changefreq: 'monthly' },
];

function escapeXml(str: string): string {
  return str
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&apos;');
}

function formatDate(dateStr?: string | null): string {
  if (!dateStr) return new Date().toISOString().split('T')[0];
  try {
    return new Date(dateStr).toISOString().split('T')[0];
  } catch {
    return new Date().toISOString().split('T')[0];
  }
}

// Uma requisição só (GET /jobs/sitemap): paginar /jobs estourava o rate limit do IP do frontend
async function fetchAllJobs(): Promise<SitemapJob[]> {
  try {
    return await fetchSitemapJobs();
  } catch (err) {
    // Backend offline — retorna apenas páginas estáticas e landing pages
    console.error('[sitemap] falha ao buscar vagas:', err);
    return [];
  }
}

export async function buildSitemapEntries(): Promise<string[]> {
  const today = new Date().toISOString().split('T')[0];

  const entries: string[] = STATIC_PAGES.map(
    (page) => `  <url>
    <loc>${escapeXml(SITE_URL + page.path)}</loc>
    <lastmod>${today}</lastmod>
    <changefreq>${page.changefreq}</changefreq>
    <priority>${page.priority}</priority>
  </url>`
  );

  // Landing pages por área, cidade e modalidade (só as que têm vagas suficientes)
  try {
    const [facets, courseFacets] = await Promise.all([fetchFacets(), fetchCourseFacets().catch(() => [])]);
    const landingPaths = allLandingPaths(buildLandingIndex(facets, courseFacets));
    for (const path of landingPaths) {
      entries.push(`  <url>
    <loc>${escapeXml(SITE_URL + path)}</loc>
    <lastmod>${today}</lastmod>
    <changefreq>daily</changefreq>
    <priority>${path === '/estagio' ? '0.9' : '0.8'}</priority>
  </url>`);
    }
  } catch (err) {
    console.error('[sitemap] falha ao buscar facetas:', err);
  }

  // Páginas por empresa (as buscas por empresa são a maior parte das impressões)
  try {
    const companies = [...buildCompanyIndex(await fetchCompanies()).values()];
    const paths = companies.length ? ['/empresa', ...companies.map((c) => companyPath(c.slug))] : [];
    for (const path of paths) {
      entries.push(`  <url>
    <loc>${escapeXml(SITE_URL + path)}</loc>
    <lastmod>${today}</lastmod>
    <changefreq>daily</changefreq>
    <priority>${path === '/empresa' ? '0.8' : '0.7'}</priority>
  </url>`);
    }
  } catch (err) {
    console.error('[sitemap] falha ao buscar empresas:', err);
  }

  const jobs = await fetchAllJobs();

  for (const job of jobs) {
    entries.push(`  <url>
    <loc>${escapeXml(`${SITE_URL}${jobPath(job)}`)}</loc>
    <lastmod>${formatDate(job.posted_at)}</lastmod>
    <changefreq>weekly</changefreq>
    <priority>0.7</priority>
  </url>`);
  }

  return entries;
}

export const GET: APIRoute = async () => {
  const entries = await buildSitemapEntries();

  const xml = `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${entries.join('\n')}
</urlset>`;

  return new Response(xml, {
    status: 200,
    headers: {
      'Content-Type': 'application/xml; charset=utf-8',
      'Cache-Control': 'public, max-age=3600',
    },
  });
};
