/**
 * Formata descrições brutas de vagas (com HTML codificado, entidades &nbsp;, títulos grudados, 
 * frases coladas sem espaço/quebra) em um HTML estruturado, com títulos de seções, parágrafos e tópicos (bullet points).
 */

function unescapeHtml(text: string): string {
  return text
    .replace(/&nbsp;/gi, ' ')
    .replace(/&amp;/gi, '&')
    .replace(/&lt;/gi, '<')
    .replace(/&gt;/gi, '>')
    .replace(/&quot;/gi, '"')
    .replace(/&#39;/gi, "'")
    .replace(/&rsquo;/gi, "'")
    .replace(/&ldquo;/gi, '"')
    .replace(/&rdquo;/gi, '"');
}

export function formatJobDescription(rawText: string): string {
  if (!rawText) return '';

  // "&nbsp; " antes de maiúscula marca o fim de uma linha no texto original (item de lista)
  let text = rawText.replace(/&nbsp;\s+(?=[A-ZÁÉÍÓÚÀÈÌÒÙÂÊÎÔÛÃÕÇ])/g, '; ');
  text = unescapeHtml(text);

  // 1. Se contiver tags de parágrafo/lista/div ricas do HTML original, retorna o HTML limpo diretamente
  const hasRichHtml = /<(p|ul|ol|li|h1|h2|h3|div|section)\b/i.test(text);
  if (hasRichHtml) {
    return text;
  }

  // Substituir tags soltas de quebra de linha por \n
  text = text.replace(/<br\s*\/?>/gi, '\n');
  text = text.replace(/<\/(p|div|li|h1|h2|h3|h4|h5|h6|tr)>/gi, '\n');
  text = text.replace(/<[^>]+>/g, '');

  // 2. Limpar títulos duplicados grudados (ex: "Requisitos e qualificaçõesRequisitos e qualificações")
  text = text.replace(/(Responsabilidades e atribuições){2,}/gi, 'Responsabilidades e atribuições');
  text = text.replace(/(Requisitos e qualificações){2,}/gi, 'Requisitos e qualificações');
  text = text.replace(/(Informações adicionais){2,}/gi, 'Informações adicionais');

  // Cabeçalhos de seção padrão (priorizando títulos completos da Gupy)
  const sectionHeaders = [
    'Responsabilidades e atribuições',
    'Requisitos e qualificações',
    'Informações adicionais',
    'Principais atividades',
    'Principais responsabilidades',
    'O que buscamos',
    'O que você precisa ter',
    'Perfil desejado',
    'Como será o seu dia a dia?',
    'O que você vai encontrar por aqui?',
    'O que oferecemos',
    'Nossos benefícios',
    'Sobre a empresa',
    'Sobre nós',
    'Quem somos',
    'Sobre a vaga',
    'Requisitos obrigatórios',
    'Requisitos desejáveis',
    'Responsabilidades',
    'Diferenciais',
    'Desejável',
    'Benefícios',
    'Atividades',
    'Pré-requisitos',
  ];
  sectionHeaders.sort((a, b) => b.length - a.length);

  // Título só com a grafia de título ("Atividades", "ATIVIDADES", nunca "atividades") e nunca seguido de
  // minúscula ("Atividades relacionadas a..." é frase). Sem isso, "Familiaridade com atividades de Marketing"
  // virava o título "atividades".
  // - Títulos de várias palavras (padrão Gupy) vêm grudados no texto: "gestão.Requisitos e qualificaçõesCursando".
  // - Títulos de uma palavra aparecem no meio da frase ("e Atividades Psicomotoras"): sem ":" depois,
  //   exigem início de linha ou pontuação antes.
  const escapeRe = (t: string) => t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const toHeader = (_m: string, before: string, title: string, colon = '') => `${before}\n\n${title}${colon}\n\n`;
  // Com ":" aceita qualquer continuação; sem ":", a próxima letra não pode ser minúscula
  const ending = `(?:[ \\t]*(:)[ \\t]*|(?![ \\t]*\\p{Ll}))`;
  sectionHeaders.forEach((header) => {
    // "Principais atividades", "Principais Atividades" ou "PRINCIPAIS ATIVIDADES"
    const titleCase = header.replace(/(^|\s)(\p{Ll})/gu, (_m, sp: string, c: string) => sp + c.toUpperCase());
    const spellings = [...new Set([header, titleCase, header.toUpperCase()])].map(escapeRe).join('|');
    if (header.includes(' ')) {
      text = text.replace(new RegExp(`()[ \\t]*(${spellings})${ending}`, 'gmu'), toHeader);
    } else {
      const afterPunctuation = new RegExp(`(^|[.!?;:)\\]#\\p{Extended_Pictographic}])[ \\t]*(${spellings})${ending}`, 'gmu');
      text = text.replace(afterPunctuation, toHeader);
      text = text.replace(new RegExp(`()(${spellings})[ \\t]*(:)[ \\t]*`, 'gmu'), toHeader);
      // Grudado dos dois lados ("análise de dadosDiferenciaisConhecimento em SQL") é quebra de seção
      text = text.replace(new RegExp(`(?<=\\p{Ll})()(${spellings})(?=\\p{Lu})`, 'gu'), toHeader);
    }
  });

  // 5. Normalizar marcadores de tópicos
  text = text.replace(/;\s*([A-ZÁÉÍÓÚÀÈÌÒÙÂÊÎÔÛÃÕÇ])/g, ';\n• $1');
  text = text.replace(/([^\n])\s*([•\-\*])\s*/g, '$1\n• ');

  // 6. Dividir em linhas para gerar HTML bem estruturado
  const lines = text.split('\n').map((l) => l.trim()).filter((l) => l.length > 0);

  const sectionHeadersLower = [
    'responsabilidades e atribuições', 'requisitos e qualificações', 'informações adicionais',
    'principais atividades', 'principais responsabilidades', 'o que buscamos', 'o que você precisa ter',
    'perfil desejado', 'como será o seu dia a dia?', 'o que você vai encontrar por aqui?',
    'o que oferecemos', 'nossos benefícios', 'sobre a empresa', 'sobre nós', 'quem somos',
    'diferenciais', 'desejável', 'benefícios', 'atividades', 'pré-requisitos',
    'sobre a vaga', 'requisitos obrigatórios', 'requisitos desejáveis', 'responsabilidades',
  ];

  let htmlResult = '';
  let inList = false;

  lines.forEach((line) => {
    const cleanLineLower = line.toLowerCase().replace(/^[•\-\*]\s*/, '').trim();
    const isHeader = sectionHeadersLower.some((h) => cleanLineLower === h || cleanLineLower === `${h}:`);

    if (isHeader) {
      if (inList) {
        htmlResult += '</ul>';
        inList = false;
      }
      const headerTitle = line.replace(/^[•\-\*]\s*/, '').replace(/:$/, '').trim();
      htmlResult += `<h3 class="text-headline-sm font-bold text-on-surface mt-6 mb-3 pt-3 border-t border-outline-variant/30">${headerTitle}</h3>`;
    // Linha terminada em ";" também é item (o primeiro item depois de um título não ganha "•")
    } else if (line.startsWith('•') || line.startsWith('-') || line.startsWith('*') || line.endsWith(';')) {
      if (!inList) {
        htmlResult += '<ul class="list-disc pl-5 my-3 space-y-1.5 text-on-surface-variant font-body-md">';
        inList = true;
      }
      const itemContent = line.replace(/^[•\-\*]\s*/, '').replace(/;+$/, '');
      htmlResult += `<li class="leading-relaxed">${itemContent}</li>`;
    } else {
      if (inList) {
        htmlResult += '</ul>';
        inList = false;
      }
      htmlResult += `<p class="mb-3 text-on-surface-variant font-body-md leading-relaxed">${line}</p>`;
    }
  });

  if (inList) {
    htmlResult += '</ul>';
  }

  return htmlResult;
}
