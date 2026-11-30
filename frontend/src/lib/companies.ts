/**
 * Páginas por empresa: /empresa/<slug>. No Search Console, as buscas por empresa ("pirelli vagas",
 * "estagio mercedes benz") são a maior parte das impressões.
 *
 * O nome vem da página de carreiras da fonte ("PIRELLI PNEUS LTDA"); o slug e o nome exibido
 * saem sem sufixo jurídico e sem caixa alta ("Pirelli Pneus", /empresa/pirelli-pneus).
 * Grafias que dão o mesmo slug viram uma página só.
 */
import { slugify } from './landing';

export const MIN_COMPANY_JOBS = 2;

const LEGAL_SUFFIX = /[\s,.-]+(ltda|ltd|s\/?\.?a\.?|eireli|epp|me|inc|incorporated|corp|corporation|limitada|s\.?\/?a)\.?$/i;
const LOWER_WORDS = new Set(['de', 'da', 'do', 'das', 'dos', 'e', 'em', 'para']);
// Partes do nome da página de carreiras que não são a empresa ("Programa de Estágio 2027", "Carreiras")
const RECRUITING_PART =
  /^(programa|est[aá]gio|estagi[aá]ri|vagas?\b|carreiras?|oportunidades?|jovens? talentos?|talentos|trabalhe|banco de talentos|gest[aã]o de carreiras|holding|\d{4}$)/i;
const RECRUITING_PREFIX =
  /^(programa de est[aá]gio|oportunidades? de est[aá]gio|est[aá]gio|trabalhe (na|no|conosco))\s*(d[aoe]s?|n[ao]s?|-|:)?\s+/i;

/** Tira enfeites da página de carreiras: "WEG - Estágio" → "WEG", "Programa de Estágio do CEPEL" → "CEPEL". */
function stripRecruitingWords(name: string): string {
  const parts = name.split(/\s+[|–—-]\s+/).map((p) => p.trim()).filter(Boolean);
  const company = parts.find((p) => !RECRUITING_PART.test(p)) ?? parts[0] ?? name;
  const withoutPrefix = company.replace(RECRUITING_PREFIX, '').trim();
  return withoutPrefix.length >= 2 ? withoutPrefix : company;
}

/** Nome para exibir: sem sufixo jurídico; nomes todos em maiúsculas ficam só com iniciais maiúsculas. */
export function cleanCompanyName(raw: string): string {
  let name = stripRecruitingWords(raw.trim().replace(/\s+/g, ' '));
  for (let i = 0; i < 3 && LEGAL_SUFFIX.test(name); i++) name = name.replace(LEGAL_SUFFIX, '').trim();
  const letters = name.replace(/[^\p{L}]/gu, '');
  if (letters.length > 3 && letters === letters.toUpperCase()) {
    const words = name.toLowerCase().split(' ');
    // Siglas continuam em maiúsculas: BRF, WEG, PPG; e CEPEL, SESC quando são o nome todo
    const acronymMax = words.length === 1 ? 5 : 3;
    name = words
      .map((word, i) => {
        if (i > 0 && LOWER_WORDS.has(word)) return word;
        if (i === 0 && word.length <= acronymMax && /^\p{L}+$/u.test(word)) return word.toUpperCase();
        return word.charAt(0).toUpperCase() + word.slice(1);
      })
      .join(' ');
  }
  return name || raw.trim();
}

export function companySlug(raw: string): string {
  return slugify(cleanCompanyName(raw));
}

export interface CompanyPage {
  slug: string;
  name: string;
  /** Grafias exatas no banco, para o filtro `company` do backend */
  spellings: string[];
  count: number;
}

export function buildCompanyIndex(rows: { company: string; count: number }[]): Map<string, CompanyPage> {
  const bySlug = new Map<string, { counts: Map<string, number>; total: number }>();
  for (const row of rows) {
    const slug = companySlug(row.company);
    if (!slug) continue;
    const entry = bySlug.get(slug) ?? { counts: new Map(), total: 0 };
    entry.counts.set(row.company, (entry.counts.get(row.company) ?? 0) + row.count);
    entry.total += row.count;
    bySlug.set(slug, entry);
  }

  const pages = new Map<string, CompanyPage>();
  for (const [slug, entry] of bySlug) {
    if (entry.total < MIN_COMPANY_JOBS) continue;
    const spellings = [...entry.counts].sort((a, b) => b[1] - a[1]).map(([name]) => name);
    pages.set(slug, { slug, name: cleanCompanyName(spellings[0]), spellings, count: entry.total });
  }
  return pages;
}

export function companyPath(slug: string): string {
  return `/empresa/${slug}`;
}
