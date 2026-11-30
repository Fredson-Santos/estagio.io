import { describe, it, expect } from 'vitest';
import { displayLocation, parseLocation } from './location';

describe('parseLocation', () => {
  it.each([
    ['São Paulo, SP', 'São Paulo', 'SP'],
    ['Rio de Janeiro - RJ', 'Rio de Janeiro', 'RJ'],
    ['Recife/pe', 'Recife', 'PE'],
  ])('separa "%s"', (raw, city, uf) => {
    expect(parseLocation(raw)).toEqual({ city, uf });
  });

  it.each([null, '', 'Remoto', 'Várias Localidades', 'Brasil'])('não inventa cidade para %s', (raw) => {
    expect(parseLocation(raw)).toBeNull();
  });
});

describe('displayLocation', () => {
  it('mantém o texto da fonte', () => {
    expect(displayLocation('Campinas, SP', 'ONSITE')).toBe('Campinas, SP');
  });

  it('só usa "Remoto" para vaga remota sem cidade', () => {
    expect(displayLocation(null, 'REMOTE')).toBe('Remoto');
    expect(displayLocation('', 'ONSITE')).toBeNull();
    expect(displayLocation('  ', 'HYBRID')).toBeNull();
  });
});
