import { describe, it, expect } from 'vitest';
import { experimental_AstroContainer as AstroContainer } from 'astro/container';
import SEO from './SEO.astro';

describe('SEO Component', () => {
  it('renderiza meta tags, titulos e links de fontes otimizados', async () => {
    const container = await AstroContainer.create();
    const html = await container.renderToString(SEO, {
      props: {
        title: 'Estágio.io - Vagas de Estágio',
        description: 'Encontre as melhores vagas de estágio em tecnologia.',
      },
    });

    expect(html).toContain('<title>Estágio.io - Vagas de Estágio</title>');
    expect(html).toContain('content="Encontre as melhores vagas de estágio em tecnologia."');
    expect(html).toContain('rel="preconnect" href="https://fonts.googleapis.com"');
    expect(html).toContain('rel="preconnect" href="https://fonts.gstatic.com"');
    
    // Valida que a URL da fonte inclui display=swap e eixos fixos otimizados (evita payload de 3.8MB)
    expect(html).toContain('family=Material+Symbols+Outlined:opsz,wght,FILL,GRAD@24,400,0,0&display=swap');
    expect(html).not.toContain('20..48,100..700');
  });

  async function renderAt(url: string) {
    const container = await AstroContainer.create();
    return container.renderToString(SEO, {
      props: { title: 'T', description: 'D' },
      request: new Request(url),
    });
  }

  it('canonical da vaga ignora query string (?page=, utm_*)', async () => {
    const html = await renderAt('https://estagio.io/vagas/abc-123?page=75&utm_campaign=google_jobs');
    expect(html).toContain('<link rel="canonical" href="https://estagio.io/vagas/abc-123">');
    expect(html).toContain('<meta property="og:url" content="https://estagio.io/vagas/abc-123">');
  });

  it('canonical da listagem preserva apenas a paginação', async () => {
    const html = await renderAt('https://estagio.io/vagas?page=3&q=dev&utm_source=x');
    expect(html).toContain('<link rel="canonical" href="https://estagio.io/vagas?page=3">');
  });

  it('canonical da landing page preserva a paginação e descarta filtros', async () => {
    const html = await renderAt('https://estagio.io/estagio/ti/sao-paulo-sp?page=2&modalidade=REMOTE');
    expect(html).toContain('<link rel="canonical" href="https://estagio.io/estagio/ti/sao-paulo-sp?page=2">');
    const first = await renderAt('https://estagio.io/estagio/ti?modalidade=HYBRID');
    expect(first).toContain('<link rel="canonical" href="https://estagio.io/estagio/ti">');
  });

  it('canonical da listagem na página 1 não leva ?page', async () => {
    const html = await renderAt('https://estagio.io/vagas?page=1');
    expect(html).toContain('<link rel="canonical" href="https://estagio.io/vagas">');
  });

  it('canonical usa o domínio de produção mesmo atrás de proxy', async () => {
    const html = await renderAt('http://127.0.0.1:4321/sobre');
    expect(html).toContain('<link rel="canonical" href="https://estagio.io/sobre">');
  });

  it('não emite robots por padrão e emite noindex quando pedido', async () => {
    const container = await AstroContainer.create();
    const normal = await container.renderToString(SEO, { props: { title: 'T', description: 'D' } });
    expect(normal).not.toContain('name="robots"');

    const hidden = await container.renderToString(SEO, { props: { title: 'T', description: 'D', noindex: true } });
    expect(hidden).toContain('<meta name="robots" content="noindex, follow">');
  });

  it('carrega a fonte Material Symbols só quando a página usa', async () => {
    const container = await AstroContainer.create();
    const withFont = await container.renderToString(SEO, { props: { title: 'T', description: 'D' } });
    expect(withFont).toContain('Material+Symbols+Outlined');

    const withoutFont = await container.renderToString(SEO, { props: { title: 'T', description: 'D', iconFont: false } });
    expect(withoutFont).not.toContain('Material+Symbols');
    expect(withoutFont).not.toContain('fonts.googleapis.com');
    expect(withoutFont).toContain('inter-latin-400-normal.woff2');
  });
});
