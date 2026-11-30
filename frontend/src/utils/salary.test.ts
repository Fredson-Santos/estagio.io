import { describe, it, expect } from 'vitest';
import { formatSalary, parseSalary, salaryFromCents } from './salary';

describe('parseSalary', () => {
  it.each([
    ['R$ 2,200.00', 2200, 2200],
    ['R$ 1,142.33', 1142.33, 1142.33],
    ['R$ 1.570 - R$ 1.900', 1570, 1900],
    ['R$ 1,700.00 a R$ 1,980.00', 1700, 1980],
    ['R$ 1.800,00', 1800, 1800],
    ['R$ 950', 950, 950],
  ])('entende "%s"', (raw, min, max) => {
    expect(parseSalary(raw)).toEqual({ min, max, from: false });
  });

  it('marca "A partir de"', () => {
    expect(parseSalary('A partir de R$ 1.875')).toEqual({ min: 1875, max: 1875, from: true });
  });

  it.each([null, '', 'A combinar', 'R$ 12', 'R$ 1.2.3.4', 'x'.repeat(100)])('ignora %s', (raw) => {
    expect(parseSalary(raw)).toBeNull();
  });
});

describe('salaryFromCents', () => {
  it('converte centavos e aceita só um dos lados', () => {
    expect(salaryFromCents(150000, 180000)).toEqual({ min: 1500, max: 1800, from: false });
    expect(salaryFromCents(150000, null)).toEqual({ min: 1500, max: 1500, from: false });
    expect(salaryFromCents(null, null)).toBeNull();
  });
});

describe('formatSalary', () => {
  it('formata em reais', () => {
    const nbsp = (s: string) => s.replace(/\s/g, ' ');
    expect(nbsp(formatSalary({ min: 2200, max: 2200, from: false })!)).toBe('R$ 2.200');
    expect(nbsp(formatSalary({ min: 1142.33, max: 1142.33, from: false })!)).toBe('R$ 1.142,33');
    expect(nbsp(formatSalary({ min: 1570, max: 1900, from: false })!)).toBe('R$ 1.570 a R$ 1.900');
    expect(nbsp(formatSalary({ min: 1875, max: 1875, from: true })!)).toBe('A partir de R$ 1.875');
    expect(formatSalary(null)).toBeNull();
  });
});
