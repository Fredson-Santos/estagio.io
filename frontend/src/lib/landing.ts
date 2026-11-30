/**
 * Landing pages de busca: /estagio/ti, /estagio/sao-paulo-sp, /estagio/remoto,
 * /estagio/ti/sao-paulo-sp e /estagio/ti/remoto.
 *
 * As páginas existem só quando há vagas suficientes (MIN_JOBS), para o Google não ver
 * páginas finas. Tudo sai das facetas do backend (contagem por área, local e modalidade).
 */
import type { JobFacet } from './types';
import { parseLocation } from '../utils/location';

export const MIN_JOBS = 5;
export const REMOTE_SLUG = 'remoto';

/** Áreas com landing. Outros e Programa de Estágio são genéricas demais para uma busca. */
export const AREA_PAGES: Record<string, { slug: string; name: string; topics: string }> = {
  TI_SOFTWARE: { slug: 'ti', name: 'TI', topics: 'desenvolvimento, suporte, infraestrutura e QA' },
  DADOS: { slug: 'dados', name: 'Dados', topics: 'análise de dados, BI, engenharia de dados e ciência de dados' },
  DESIGN: { slug: 'design', name: 'Design', topics: 'UX, UI, design gráfico e produto' },
  MARKETING: { slug: 'marketing', name: 'Marketing', topics: 'marketing digital, comunicação, conteúdo e redes sociais' },
  NEGOCIOS: { slug: 'negocios', name: 'Vendas e Negócios', topics: 'administração, vendas, comercial e operações' },
  RH: { slug: 'rh', name: 'RH', topics: 'recrutamento, departamento pessoal e gestão de pessoas' },
  FINANCAS: { slug: 'financas', name: 'Finanças', topics: 'contabilidade, controladoria, finanças e mercado financeiro' },
  ENGENHARIA_OUTRAS: { slug: 'engenharia', name: 'Engenharia', topics: 'engenharia civil, mecânica, elétrica, produção e química' },
  DIREITO: { slug: 'direito', name: 'Direito', topics: 'escritórios de advocacia, jurídico de empresas e compliance' },
};

const AREA_BY_SLUG = new Map(Object.entries(AREA_PAGES).map(([area, page]) => [page.slug, area]));

export function slugify(text: string): string {
  return text
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '');
}

export function citySlug(city: string, uf: string): string {
  return `${slugify(city)}-${uf.toLowerCase()}`;
}

export interface CityPage {
  slug: string;
  city: string;
  uf: string;
  /** Texto usado no filtro de local do backend ("São Paulo, SP"); o backend ignora acentos */
  location: string;
  count: number;
}

export interface AreaPage {
  slug: string;
  area: string;
  name: string;
  topics: string;
  count: number;
}

export interface LandingIndex {
  areas: AreaPage[];
  cities: CityPage[];
  remoteCount: number;
  /** Contagens por combinação: "ti/sao-paulo-sp", "ti/remoto" */
  combos: Map<string, number>;
}

export function buildLandingIndex(facets: JobFacet[]): LandingIndex {
  const areaCounts = new Map<string, number>();
  // Por slug de cidade: contagem e a grafia mais comum ("São Paulo" e "Sao Paulo" são a mesma página)
  const cityCounts = new Map<string, { city: string; uf: string; count: number; spellings: Map<string, number> }>();
  const combos = new Map<string, number>();
  let remoteCount = 0;

  const add = (map: Map<string, number>, key: string, n: number) => map.set(key, (map.get(key) ?? 0) + n);

  for (const f of facets) {
    const areaPage = AREA_PAGES[f.area];
    if (areaPage) add(areaCounts, f.area, f.count);

    if (f.modality === 'REMOTE') {
      remoteCount += f.count;
      if (areaPage) add(combos, `${areaPage.slug}/${REMOTE_SLUG}`, f.count);
    }

    const parsed = parseLocation(f.location);
    if (!parsed) continue;
    const slug = citySlug(parsed.city, parsed.uf);
    const entry = cityCounts.get(slug) ?? { city: parsed.city, uf: parsed.uf, count: 0, spellings: new Map() };
    entry.count += f.count;
    add(entry.spellings, parsed.city, f.count);
    cityCounts.set(slug, entry);
    if (areaPage) add(combos, `${areaPage.slug}/${slug}`, f.count);
  }

  const areas = [...areaCounts]
    .filter(([, count]) => count >= MIN_JOBS)
    .map(([area, count]) => ({ ...AREA_PAGES[area], area, count }))
    .sort((a, b) => b.count - a.count);

  const cities = [...cityCounts]
    .filter(([, c]) => c.count >= MIN_JOBS)
    .map(([slug, c]) => {
      const city = [...c.spellings].sort((a, b) => b[1] - a[1])[0][0];
      return { slug, city, uf: c.uf, location: `${city}, ${c.uf}`, count: c.count };
    })
    .sort((a, b) => b.count - a.count);

  for (const [key, count] of combos) if (count < MIN_JOBS) combos.delete(key);

  return { areas, cities, remoteCount, combos };
}

export type LandingTarget =
  | { kind: 'area'; area: AreaPage }
  | { kind: 'city'; city: CityPage }
  | { kind: 'remote' }
  | { kind: 'area-city'; area: AreaPage; city: CityPage }
  | { kind: 'area-remote'; area: AreaPage };

/** Interpreta /estagio/<a>[/<b>]; null quando a página não existe ou tem poucas vagas. */
export function resolveLanding(index: LandingIndex, segments: string[]): LandingTarget | null {
  const [first, second, ...rest] = segments;
  if (!first || rest.length) return null;

  const area = AREA_BY_SLUG.has(first) ? index.areas.find((a) => a.slug === first) : undefined;

  if (!second) {
    if (AREA_BY_SLUG.has(first)) return area ? { kind: 'area', area } : null;
    if (first === REMOTE_SLUG) return index.remoteCount >= MIN_JOBS ? { kind: 'remote' } : null;
    const city = index.cities.find((c) => c.slug === first);
    return city ? { kind: 'city', city } : null;
  }

  if (!area || !index.combos.has(`${first}/${second}`)) return null;
  if (second === REMOTE_SLUG) return { kind: 'area-remote', area };
  const city = index.cities.find((c) => c.slug === second);
  return city ? { kind: 'area-city', area, city } : null;
}

export function landingPath(area?: AreaPage | null, city?: CityPage | 'remote' | null): string {
  const parts = ['/estagio'];
  if (area) parts.push(area.slug);
  if (city === 'remote') parts.push(REMOTE_SLUG);
  else if (city) parts.push(city.slug);
  return parts.join('/');
}

/** Todas as URLs de landing que existem (sitemap). */
export function allLandingPaths(index: LandingIndex): string[] {
  // Sem nenhuma página, o hub /estagio ficaria vazio: fora do sitemap
  if (!index.areas.length && !index.cities.length && index.remoteCount < MIN_JOBS) return [];
  const paths = ['/estagio'];
  for (const a of index.areas) paths.push(`/estagio/${a.slug}`);
  for (const c of index.cities) paths.push(`/estagio/${c.slug}`);
  if (index.remoteCount >= MIN_JOBS) paths.push(`/estagio/${REMOTE_SLUG}`);
  for (const key of index.combos.keys()) {
    const [areaSlug, second] = key.split('/');
    // Combinação só vale se a área e a cidade também têm página própria
    if (!index.areas.some((a) => a.slug === areaSlug)) continue;
    if (second !== REMOTE_SLUG && !index.cities.some((c) => c.slug === second)) continue;
    paths.push(`/estagio/${key}`);
  }
  return paths;
}
