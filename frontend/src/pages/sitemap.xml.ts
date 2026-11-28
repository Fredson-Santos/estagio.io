import type { APIRoute } from 'astro';
import { fetchJobs } from '../lib/api';
import type { Job } from '../lib/types';

const SITE_URL = 'https://estagio.io';
// O backend limita `limit` a 100 por requisição (jobs.py: le=100).
const PAGE_SIZE = 100;
const MAX_JOBS = 5000;
// Poucas requisições simultâneas: o backend aplica rate limit por IP
const CONCURRENCY = 4;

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

async function fetchAllJobs(): Promise<Job[]> {
  const jobs: Job[] = [];
  try {
    const first = await fetchJobs(`/jobs?skip=0&limit=${PAGE_SIZE}`);
    jobs.push(...first.items);

    const total = Math.min(first.total ?? 0, MAX_JOBS);
    const skips: number[] = [];
    for (let skip = PAGE_SIZE; skip < total; skip += PAGE_SIZE) skips.push(skip);

    for (let i = 0; i < skips.length; i += CONCURRENCY) {
      const batch = skips.slice(i, i + CONCURRENCY);
      const pages = await Promise.allSettled(
        batch.map((skip) => fetchJobs(`/jobs?skip=${skip}&limit=${PAGE_SIZE}`))
      );
      for (const page of pages) {
        if (page.status === 'fulfilled') jobs.push(...page.value.items);
        else console.error('[sitemap] falha ao buscar página de vagas:', page.reason);
      }
    }
  } catch (err) {
    // Backend offline — retorna apenas páginas estáticas
    console.error('[sitemap] falha ao buscar vagas:', err);
  }

  // Deduplica caso a ordenação mude entre as páginas
  const seen = new Set<string>();
  return jobs.filter((job) => (seen.has(job.id) ? false : (seen.add(job.id), true)));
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

  const jobs = await fetchAllJobs();

  for (const job of jobs) {
    entries.push(`  <url>
    <loc>${escapeXml(`${SITE_URL}/vagas/${job.id}`)}</loc>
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
