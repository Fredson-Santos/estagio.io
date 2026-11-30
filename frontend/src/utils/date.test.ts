import { describe, it, expect } from 'vitest';
import { postedLabel, shortDate } from './date';

const NOW = new Date('2026-11-28T15:00:00Z');

describe('postedLabel', () => {
  it.each([
    ['2026-11-28T10:00:00Z', 'Hoje'],
    ['2026-11-27T10:00:00Z', 'Ontem'],
    ['2026-11-24T10:00:00Z', 'Há 4 dias'],
    ['2026-11-01T10:00:00Z', '01/11/2026'],
  ])('%s → %s', (iso, label) => {
    expect(postedLabel(iso, NOW)).toBe(label);
  });

  it('cai em "Recente" sem data válida', () => {
    expect(postedLabel(null, NOW)).toBe('Recente');
    expect(postedLabel('lixo', NOW)).toBe('Recente');
  });
});

describe('shortDate', () => {
  it('formata dia e mês no fuso de Brasília', () => {
    expect(shortDate('2026-12-15T23:59:00Z')).toBe('15/12');
    expect(shortDate('2026-12-16T01:00:00Z')).toBe('15/12');
    expect(shortDate(null)).toBeNull();
  });
});
