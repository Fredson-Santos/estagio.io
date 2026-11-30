/**
 * Bolsas chegam em formatos variados das fontes:
 * "R$ 2,200.00", "R$ 1.570 - R$ 1.900", "A partir de R$ 1.875", "R$ 1,700.00 a R$ 1,980.00".
 */
export interface ParsedSalary {
  min: number;
  max: number;
  from: boolean; // "A partir de"
}

const MIN_VALUE = 100;
const MAX_VALUE = 50000;

function parseAmount(raw: string): number | null {
  const s = raw.replace(/[.,]$/, '');
  let integer = s;
  let decimals = '';
  const dec = s.match(/^(.*)[.,](\d{2})$/);
  if (dec) {
    integer = dec[1];
    decimals = dec[2];
  }
  // O que sobrou de "." ou "," na parte inteira são separadores de milhar
  if (!/^(\d{1,3}([.,]\d{3})*|\d+)$/.test(integer)) return null;
  const value = Number(integer.replace(/[.,]/g, '') + (decimals ? `.${decimals}` : ''));
  return Number.isFinite(value) ? value : null;
}

export function parseSalary(salary?: string | null): ParsedSalary | null {
  if (!salary || salary.length > 80) return null;
  const amounts = [...salary.matchAll(/R\$\s*([\d.,]+)/gi)]
    .map((m) => parseAmount(m[1]))
    .filter((v): v is number => v !== null && v >= MIN_VALUE && v <= MAX_VALUE);
  if (amounts.length === 0) return null;
  return {
    min: Math.min(...amounts),
    max: Math.max(...amounts),
    from: /a partir de/i.test(salary),
  };
}

export function salaryFromCents(min?: number | null, max?: number | null): ParsedSalary | null {
  const lo = min ?? max;
  const hi = max ?? min;
  if (!lo || !hi) return null;
  return { min: lo / 100, max: hi / 100, from: false };
}

const brl = (value: number) =>
  value.toLocaleString('pt-BR', {
    style: 'currency',
    currency: 'BRL',
    minimumFractionDigits: Number.isInteger(value) ? 0 : 2,
    maximumFractionDigits: 2,
  });

export function formatSalary(parsed: ParsedSalary | null): string | null {
  if (!parsed) return null;
  if (parsed.from) return `A partir de ${brl(parsed.min)}`;
  if (parsed.min === parsed.max) return brl(parsed.min);
  return `${brl(parsed.min)} a ${brl(parsed.max)}`;
}
