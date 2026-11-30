import { describe, it, expect } from 'vitest';
import { jobIdFromParam, jobParam, jobPath, jobSlug } from './jobUrl';

const ID = '16759109-5fba-4c84-8263-e6dd04585539';

describe('URL da vaga', () => {
  it('junta título e empresa sem acentos', () => {
    expect(jobSlug('Estágio em TI', 'Mercedes-Benz do Brasil')).toBe('estagio-em-ti-mercedes-benz-do-brasil');
    expect(jobPath({ id: ID, title: 'Estágio Comercial', company: 'SolMirandaRh' })).toBe(
      `/vagas/estagio-comercial-solmirandarh-${ID}`,
    );
  });

  it('limita o slug numa fronteira de palavra', () => {
    const slug = jobSlug('Estágio em Engenharia de Produção com foco em melhoria contínua e qualidade industrial', 'Empresa Brasileira de Exemplo');
    expect(slug.length).toBeLessThanOrEqual(80);
    expect(slug.endsWith('-')).toBe(false);
    expect(slug.startsWith('estagio-em-engenharia-de-producao')).toBe(true);
  });

  it('usa só o id quando não há texto', () => {
    expect(jobParam({ id: ID, title: '', company: '' })).toBe(ID);
  });

  it.each([
    [`estagio-em-ti-acme-${ID}`, ID],
    [ID, ID],
    [`ESTAGIO-${ID.toUpperCase()}`, ID],
    ['nao-e-uuid', 'nao-e-uuid'],
  ])('extrai o id de %s', (param, id) => {
    expect(jobIdFromParam(param)).toBe(id);
  });
});
