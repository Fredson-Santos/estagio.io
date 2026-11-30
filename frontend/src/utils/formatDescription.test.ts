import { describe, it, expect } from 'vitest';
import { formatJobDescription } from './formatDescription';

describe('formatJobDescription', () => {
  it('should unescape &nbsp; and format HTML', () => {
    const raw = 'Estados Unidos.&nbsp;Na Software.com.br prezamos pelo respeito.';
    const formatted = formatJobDescription(raw);
    expect(formatted).not.toContain('&nbsp;');
    expect(formatted).toContain('Estados Unidos. Na Software.com.br');
  });

  it('should format semicolon separated lists into bullet points', () => {
    const raw = 'Responsabilidades;Atuar ativamente;Auxiliar os consultores';
    const formatted = formatJobDescription(raw);
    expect(formatted).toContain('<ul class="list-disc pl-5 my-3 space-y-1.5 text-on-surface-variant font-body-md">');
  });
});

describe('formatJobDescription: títulos só no começo de seção', () => {
  // Texto real (abler.in): tudo numa linha, itens separados por ";" ou "&nbsp; "
  const RAW = 'Sobre a vaga A SolMirandaRH em parceria com empresa no ramo educacional, está em busca de um estagiário(a). Responsabilidades Prospecção de alunos através do WhatsApp; Criação de conteúdo para redes sociais (Instagram, LinkedIn)&nbsp; Criação de vídeos internos; Apoiar o time comercial; Requisitos obrigatórios: Estudante de graduação em Administração; Conhecimento no pacote Office Familiaridade com atividades de Marketing, Comercial e Vendas; Requisitos desejáveis: Familiaridade com atividades de Marketing; Conhecimento básico em planilhas';
  const html = formatJobDescription(RAW);
  const headings = [...html.matchAll(/<h3[^>]*>([^<]*)<\/h3>/g)].map((m) => m[1]);
  const items = [...html.matchAll(/<li[^>]*>([^<]*)<\/li>/g)].map((m) => m[1]);

  it('não transforma "atividades" no meio da frase em título', () => {
    expect(headings).toEqual(['Sobre a vaga', 'Responsabilidades', 'Requisitos obrigatórios', 'Requisitos desejáveis']);
    expect(items).toContain('Familiaridade com atividades de Marketing');
  });

  it('o primeiro item depois do título também vira tópico', () => {
    expect(items[0]).toBe('Prospecção de alunos através do WhatsApp');
    expect(items).toContain('Criação de vídeos internos');
    expect(items).toContain('Estudante de graduação em Administração');
    expect(items).toContain('Conhecimento básico em planilhas');
  });

  it('mantém títulos com minúscula seguinte como texto ("Atividades de rotina")', () => {
    const out = formatJobDescription('Você vai ajudar nas Atividades de rotina do time.');
    expect(out).not.toContain('<h3');
  });
});

describe('formatJobDescription: itens sem ";" sobrando', () => {
  it('remove ";" repetido no fim do item ("captação;&nbsp; Sugestão")', () => {
    const out = formatJobDescription('Responsabilidades Divulgar a marca com foco em captação;&nbsp; Sugestão de artes; Apoiar o time');
    expect(out).toContain('<li class="leading-relaxed">Divulgar a marca com foco em captação</li>');
  });
});
