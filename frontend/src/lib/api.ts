import type { AdminStats, CourseFacet, Job, JobFacet, JobFacetsResponse, JobListResponse, PlatformResponse } from './types';

export function getBackendUrl(): string {
  if (typeof process !== 'undefined' && process.env && process.env.BACKEND_URL) {
    return process.env.BACKEND_URL;
  }
  return import.meta.env.BACKEND_URL || 'http://127.0.0.1:8000';
}

export function getAdminApiKey(): string {
  if (typeof process !== 'undefined' && process.env && process.env.ADMIN_API_KEY) {
    return process.env.ADMIN_API_KEY;
  }
  return import.meta.env.ADMIN_API_KEY || '';
}

const REQUEST_TIMEOUT_MS = 8000;

/**
 * IP do visitante, como visto pelo proxy reverso (Traefik define X-Real-Ip).
 * Sem ele, o backend enxerga todas as requisições do SSR como vindas do
 * container do frontend e o rate limit vira um limite global.
 */
export function getClientIp(request: Request): string | undefined {
  const realIp = request.headers.get('x-real-ip')?.trim();
  if (realIp) return realIp;
  // O último salto do X-Forwarded-For foi adicionado pelo proxy (não é forjável pelo cliente)
  const forwarded = request.headers.get('x-forwarded-for');
  const last = forwarded?.split(',').map((ip) => ip.trim()).filter(Boolean).pop();
  return last || undefined;
}

function backendHeaders(clientIp?: string): Record<string, string> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (clientIp) headers['X-Forwarded-For'] = clientIp;
  return headers;
}

/**
 * GET ao backend com uma nova tentativa em falha de conexão.
 * O pool do Node reaproveita conexões ociosas; se o uvicorn fechar uma delas no mesmo
 * instante, o fetch falha com "other side closed" e a página viraria 503 à toa.
 * Timeout não é repetido (o backend está lento, insistir só piora).
 */
async function backendGet(url: string, headers: Record<string, string>): Promise<Response> {
  try {
    return await fetch(url, { headers, signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS) });
  } catch (e) {
    const name = (e as Error).name;
    if (name === 'TimeoutError' || name === 'AbortError') throw e;
    return fetch(url, { headers, signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS) });
  }
}

export async function fetchJobs(path: string, clientIp?: string): Promise<JobListResponse> {
  const backendUrl = getBackendUrl();
  const url = `${backendUrl}/api/v1${path}`;
  const response = await backendGet(url, backendHeaders(clientIp));
  if (!response.ok) {
    throw new Error(`Backend ${response.status}`);
  }
  return (await response.json()) as JobListResponse;
}

export async function fetchJob(id: string, clientIp?: string): Promise<Job> {
  const backendUrl = getBackendUrl();
  const url = `${backendUrl}/api/v1/jobs/${encodeURIComponent(id)}`;
  const response = await backendGet(url, backendHeaders(clientIp));
  if (!response.ok) {
    throw new Error(`Backend ${response.status}`);
  }
  return (await response.json()) as Job;
}

export interface SitemapJob {
  id: string;
  title?: string | null;
  company?: string | null;
  posted_at: string | null;
}

/** Id, título, empresa e data de todas as vagas ativas, em uma requisição (sitemap). */
export async function fetchSitemapJobs(): Promise<SitemapJob[]> {
  const response = await backendGet(`${getBackendUrl()}/api/v1/jobs/sitemap`, backendHeaders());
  if (!response.ok) {
    throw new Error(`Backend ${response.status}`);
  }
  return (await response.json()) as SitemapJob[];
}

// Facetas mudam só a cada coleta (6h): cache curto em memória evita uma consulta por página
const FACETS_TTL_MS = 10 * 60 * 1000;
let facetsCache: { at: number; items: JobFacet[] } | null = null;

/** Contagem de vagas ativas por área, local e modalidade (base das landing pages). */
export async function fetchFacets(clientIp?: string): Promise<JobFacet[]> {
  if (facetsCache && Date.now() - facetsCache.at < FACETS_TTL_MS) return facetsCache.items;
  const response = await backendGet(`${getBackendUrl()}/api/v1/jobs/facets`, backendHeaders(clientIp));
  if (!response.ok) {
    throw new Error(`Backend ${response.status}`);
  }
  const data = (await response.json()) as JobFacetsResponse;
  facetsCache = { at: Date.now(), items: data.items };
  return data.items;
}

let courseFacetsCache: { at: number; items: CourseFacet[] } | null = null;

/** Vagas ativas por curso, local e modalidade (landing pages /estagio/<curso>). */
export async function fetchCourseFacets(clientIp?: string): Promise<CourseFacet[]> {
  if (courseFacetsCache && Date.now() - courseFacetsCache.at < FACETS_TTL_MS) return courseFacetsCache.items;
  const response = await backendGet(`${getBackendUrl()}/api/v1/jobs/course-facets`, backendHeaders(clientIp));
  if (!response.ok) {
    throw new Error(`Backend ${response.status}`);
  }
  const items = (await response.json()) as CourseFacet[];
  courseFacetsCache = { at: Date.now(), items };
  return items;
}

let companiesCache: { at: number; items: { company: string; count: number }[] } | null = null;

/** Vagas ativas por empresa (base das páginas /empresa/<slug>). */
export async function fetchCompanies(clientIp?: string): Promise<{ company: string; count: number }[]> {
  if (companiesCache && Date.now() - companiesCache.at < FACETS_TTL_MS) return companiesCache.items;
  const response = await backendGet(`${getBackendUrl()}/api/v1/jobs/companies`, backendHeaders(clientIp));
  if (!response.ok) {
    throw new Error(`Backend ${response.status}`);
  }
  const items = (await response.json()) as { company: string; count: number }[];
  companiesCache = { at: Date.now(), items };
  return items;
}

/** Só para testes */
export function clearFacetsCache(): void {
  facetsCache = null;
  companiesCache = null;
  courseFacetsCache = null;
}

export async function fetchPlatforms(clientIp?: string): Promise<PlatformResponse[]> {
  const backendUrl = getBackendUrl();
  const url = `${backendUrl}/api/v1/jobs/platforms`;
  const response = await backendGet(url, backendHeaders(clientIp));
  if (!response.ok) return [];
  return (await response.json()) as PlatformResponse[];
}

export async function fetchAdminStats(): Promise<AdminStats> {
  const backendUrl = getBackendUrl();
  const url = `${backendUrl}/api/v1/admin/stats`;
  const response = await fetch(url, {
    headers: {
      Accept: 'application/json',
      'X-Admin-Key': getAdminApiKey(),
    },
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
  });
  if (!response.ok) {
    throw new Error(`Backend ${response.status}`);
  }
  return (await response.json()) as AdminStats;
}
