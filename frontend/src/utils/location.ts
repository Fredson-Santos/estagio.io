/**
 * Localização das vagas vem como "Cidade, UF" (padrão das fontes), "Remoto"
 * ou textos genéricos como "Várias Localidades".
 */
export interface ParsedLocation {
  city: string;
  uf: string;
}

const LOCATION_RE = /^\s*(.+?)\s*[,\-/]\s*([A-Za-z]{2})\s*$/;

export function parseLocation(location?: string | null): ParsedLocation | null {
  if (!location) return null;
  const match = location.match(LOCATION_RE);
  if (!match) return null;
  return { city: match[1].trim(), uf: match[2].toUpperCase() };
}

/**
 * Texto de local exibido ao visitante. Vaga sem cidade só vira "Remoto"
 * quando a modalidade é de fato remota; caso contrário não exibimos nada.
 */
export function displayLocation(location?: string | null, modality?: string | null): string | null {
  const clean = location?.trim();
  if (clean) return clean;
  return String(modality || '').toUpperCase() === 'REMOTE' ? 'Remoto' : null;
}
