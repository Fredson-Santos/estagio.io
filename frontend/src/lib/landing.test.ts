import { describe, it, expect } from 'vitest';
import { allLandingPaths, buildLandingIndex, citySlug, resolveLanding, slugify } from './landing';
import type { JobFacet } from './types';

const f = (area: string, location: string | null, modality: string, count: number): JobFacet => ({ area, location, modality, count });

const FACETS: JobFacet[] = [
  f('TI_SOFTWARE', 'São Paulo, SP', 'HYBRID', 6),
  f('TI_SOFTWARE', 'Sao Paulo, SP', 'ONSITE', 1), // mesma cidade, sem acento
  f('TI_SOFTWARE', 'Remoto', 'REMOTE', 5),
  f('TI_SOFTWARE', 'Recife, PE', 'ONSITE', 2),
  f('DIREITO', 'São Paulo, SP', 'ONSITE', 3),
  f('OUTROS', 'São Paulo, SP', 'ONSITE', 40),
  f('OUTROS', 'Recife, PE', 'ONSITE', 4),
  f('OUTROS', 'Várias Localidades', 'HYBRID', 9),
];

describe('slugs', () => {
  it('remove acentos e inclui a UF', () => {
    expect(slugify('São Paulo')).toBe('sao-paulo');
    expect(citySlug('Foz do Iguaçu', 'PR')).toBe('foz-do-iguacu-pr');
  });
});

describe('buildLandingIndex', () => {
  const index = buildLandingIndex(FACETS);

  it('só cria páginas com o mínimo de vagas', () => {
    expect(index.areas.map((a) => a.slug)).toEqual(['ti']); // Direito tem 3; Outros é genérica
    expect(index.cities.map((c) => c.slug)).toEqual(['sao-paulo-sp', 'recife-pe']);
    expect(index.remoteCount).toBe(5);
  });

  it('junta grafias da mesma cidade e usa a mais comum', () => {
    const sp = index.cities.find((c) => c.slug === 'sao-paulo-sp')!;
    expect(sp.count).toBe(50);
    expect(sp.city).toBe('São Paulo');
    expect(sp.location).toBe('São Paulo, SP');
  });

  it('conta combinações área + cidade e área + remoto', () => {
    expect(index.combos.get('ti/sao-paulo-sp')).toBe(7);
    expect(index.combos.get('ti/remoto')).toBe(5);
    expect(index.combos.has('ti/recife-pe')).toBe(false);
  });
});

describe('resolveLanding', () => {
  const index = buildLandingIndex(FACETS);

  it.each([
    [['ti'], 'area'],
    [['sao-paulo-sp'], 'city'],
    [['remoto'], 'remote'],
    [['ti', 'sao-paulo-sp'], 'area-city'],
    [['ti', 'remoto'], 'area-remote'],
  ])('%j → %s', (segments, kind) => {
    expect(resolveLanding(index, segments)?.kind).toBe(kind);
  });

  it.each([[['direito']], [['ti', 'recife-pe']], [['cidade-inexistente-xx']], [['ti', 'sao-paulo-sp', 'extra']], [['outros']]])(
    'devolve null para %j',
    (segments) => {
      expect(resolveLanding(index, segments)).toBeNull();
    },
  );
});

describe('allLandingPaths', () => {
  it('lista o hub, áreas, cidades, remoto e combinações', () => {
    expect(allLandingPaths(buildLandingIndex(FACETS)).sort()).toEqual([
      '/estagio',
      '/estagio/recife-pe',
      '/estagio/remoto',
      '/estagio/sao-paulo-sp',
      '/estagio/ti',
      '/estagio/ti/remoto',
      '/estagio/ti/sao-paulo-sp',
    ]);
  });

  it('fica vazio sem vagas', () => {
    expect(allLandingPaths(buildLandingIndex([]))).toEqual([]);
  });
});

describe('cursos', () => {
  const COURSES = [
    { course: 'pedagogia', name: 'Pedagogia', location: 'São Paulo, SP', modality: 'ONSITE', count: 6 },
    { course: 'pedagogia', name: 'Pedagogia', location: 'Remoto', modality: 'REMOTE', count: 5 },
    { course: 'enfermagem', name: 'Enfermagem', location: 'Recife, PE', modality: 'ONSITE', count: 3 },
  ];
  const index = buildLandingIndex(FACETS, COURSES);

  it('cria página de curso com o mínimo de vagas, sem mexer nas contagens de cidade', () => {
    expect(index.courses.map((c) => [c.slug, c.kind, c.count])).toEqual([['pedagogia', 'course', 11]]);
    expect(index.cities.find((c) => c.slug === 'sao-paulo-sp')!.count).toBe(50);
  });

  it('resolve curso, curso + cidade e curso + remoto', () => {
    expect(resolveLanding(index, ['pedagogia'])?.kind).toBe('area');
    expect(resolveLanding(index, ['pedagogia', 'sao-paulo-sp'])?.kind).toBe('area-city');
    expect(resolveLanding(index, ['pedagogia', 'remoto'])?.kind).toBe('area-remote');
    expect(resolveLanding(index, ['enfermagem'])).toBeNull();
  });

  it('entra no sitemap', () => {
    const paths = allLandingPaths(index);
    expect(paths).toContain('/estagio/pedagogia');
    expect(paths).toContain('/estagio/pedagogia/sao-paulo-sp');
    expect(paths).toContain('/estagio/pedagogia/remoto');
    expect(paths).not.toContain('/estagio/enfermagem');
  });
});
