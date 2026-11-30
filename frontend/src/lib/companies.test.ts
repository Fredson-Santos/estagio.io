import { describe, it, expect } from 'vitest';
import { buildCompanyIndex, cleanCompanyName, companySlug } from './companies';

describe('nome e slug da empresa', () => {
  it.each([
    ['PIRELLI PNEUS LTDA', 'Pirelli Pneus', 'pirelli-pneus'],
    ['MEDLEY FARMACEUTICA LTDA', 'Medley Farmaceutica', 'medley-farmaceutica'],
    ['INGREDION INCORPORATED', 'Ingredion', 'ingredion'],
    ['Mercedes-Benz', 'Mercedes-Benz', 'mercedes-benz'],
    ['BRF S.A.', 'BRF', 'brf'],
    ['WEG S/A', 'WEG', 'weg'],
    ['Banco do Brasil S.A', 'Banco do Brasil', 'banco-do-brasil'],
    ['CAIXA ECONOMICA FEDERAL', 'Caixa Economica Federal', 'caixa-economica-federal'],
    ["Rede D'Or", "Rede D'Or", 'rede-d-or'],
    ['WEG - Estágio', 'WEG', 'weg'],
    ['Casa dos Ventos | Programa de Estágio 2027', 'Casa dos Ventos', 'casa-dos-ventos'],
    ['Programa de Estágio | Tecon Suape', 'Tecon Suape', 'tecon-suape'],
    ['Pague Menos | Vagas na Matriz Administrativa em Fortaleza - CE', 'Pague Menos', 'pague-menos'],
    ['Programa de Estágio do CEPEL', 'CEPEL', 'cepel'],
    ['Programa de Estágio Coca-Cola Andina Brasil', 'Coca-Cola Andina Brasil', 'coca-cola-andina-brasil'],
    ['Oportunidades de Estágio - Böllhoff Brasil', 'Böllhoff Brasil', 'bollhoff-brasil'],
    ['Votorantim Cimentos - Jovens Talentos ', 'Votorantim Cimentos', 'votorantim-cimentos'],
    ['Trabalhe na Mills', 'Mills', 'mills'],
    ['Nube - Vagas', 'Nube', 'nube'],
    ['Brado | Carreiras', 'Brado', 'brado'],
  ])('%s → %s (%s)', (raw, name, slug) => {
    expect(cleanCompanyName(raw)).toBe(name);
    expect(companySlug(raw)).toBe(slug);
  });
});

describe('buildCompanyIndex', () => {
  const index = buildCompanyIndex([
    { company: 'PIRELLI PNEUS LTDA', count: 6 },
    { company: 'Pirelli Pneus', count: 1 },
    { company: 'ACME', count: 1 },
  ]);

  it('junta grafias do mesmo slug e usa a mais comum no nome', () => {
    const pirelli = index.get('pirelli-pneus')!;
    expect(pirelli.count).toBe(7);
    expect(pirelli.name).toBe('Pirelli Pneus');
    expect(pirelli.spellings).toEqual(['PIRELLI PNEUS LTDA', 'Pirelli Pneus']);
  });

  it('não cria página para empresa com uma vaga só', () => {
    expect(index.has('acme')).toBe(false);
  });
});
