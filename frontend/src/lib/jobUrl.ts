/**
 * URL da vaga: /vagas/<slug>-<uuid>, ex.: /vagas/estagio-em-ti-mercedes-benz-16759109-5fba-4c84-8263-e6dd04585539.
 *
 * Título e empresa na URL ajudam nas buscas por empresa ("estágio mercedes benz"), que são a maior
 * parte das consultas no Search Console. A vaga é encontrada pelo UUID do fim; o slug é só texto,
 * então um título alterado não quebra links antigos (a página redireciona para o slug atual).
 */
import { slugify } from './landing';

const MAX_SLUG_LENGTH = 80;
const UUID_AT_END = /([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$/i;

export function jobSlug(title?: string | null, company?: string | null): string {
  const slug = slugify(`${title ?? ''} ${company ?? ''}`);
  if (slug.length <= MAX_SLUG_LENGTH) return slug;
  // Corta numa fronteira de palavra
  const cut = slug.slice(0, MAX_SLUG_LENGTH);
  const lastDash = cut.lastIndexOf('-');
  return lastDash > 20 ? cut.slice(0, lastDash) : cut;
}

/** Último segmento da URL: "<slug>-<uuid>" (ou só "<uuid>" quando não há título). */
export function jobParam(job: { id: string; title?: string | null; company?: string | null }): string {
  const slug = jobSlug(job.title, job.company);
  return slug ? `${slug}-${job.id}` : job.id;
}

export function jobPath(job: { id: string; title?: string | null; company?: string | null }): string {
  return `/vagas/${jobParam(job)}`;
}

/** Extrai o id da vaga do parâmetro da URL; sem UUID no fim, devolve o próprio parâmetro. */
export function jobIdFromParam(param: string): string {
  return param.match(UUID_AT_END)?.[1].toLowerCase() ?? param;
}
