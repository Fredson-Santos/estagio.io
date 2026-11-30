const DAY_MS = 1000 * 60 * 60 * 24;

/** "Hoje", "Ontem", "Há N dias" ou a data, para quando a vaga foi publicada. */
export function postedLabel(iso?: string | null, now: Date = new Date()): string {
  if (!iso) return 'Recente';
  const posted = new Date(iso);
  if (Number.isNaN(posted.getTime())) return 'Recente';
  const diffDays = Math.floor((now.getTime() - posted.getTime()) / DAY_MS);
  if (diffDays <= 0) return 'Hoje';
  if (diffDays === 1) return 'Ontem';
  if (diffDays < 7) return `Há ${diffDays} dias`;
  return posted.toLocaleDateString('pt-BR', { timeZone: 'America/Sao_Paulo' });
}

/** "15/12" para prazos de inscrição. */
export function shortDate(iso?: string | null): string | null {
  if (!iso) return null;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return null;
  return d.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit', timeZone: 'America/Sao_Paulo' });
}
