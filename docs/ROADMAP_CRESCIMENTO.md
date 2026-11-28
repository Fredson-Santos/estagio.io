# Roadmap estagio.io — Crescimento de visitas

> Atualizado em 28/11/2026

## Contexto

O caminho mais curto para mais visitas é o Google. O visitante típico chega pelo celular, direto na página de uma vaga, vindo da busca orgânica ou do Google Jobs (URLs com `utm_campaign=google_jobs`). Por isso, qualidade, quantidade e atualização das páginas de vaga pesam mais que qualquer outra mudança.

Ponto de partida, pelo Search Console e pelo banco de produção (28/11/2026):

- 2.728 cliques e 53 mil impressões em 90 dias, com +217% nos últimos 28 dias.
- 4.571 vagas ativas, das quais cerca de 4.000 provavelmente já estão encerradas na origem.
- Entre 0 e 16 vagas novas por execução do ETL, que roda a cada 6h.
- O sitemap tinha só 3 URLs, e o canonical incluía `?page=` e `utm_*` (já corrigidos localmente, falta commit e deploy).

A ordem das fases segue o impacto: primeiro parar de perder tráfego, depois converter melhor quem chega, depois criar novas portas de entrada.

```mermaid
flowchart LR
    F0["Fase 0 · Base<br/>1–2 semanas<br/>vagas vivas, sem bugs"] --> F1["Fase 1 · Mobile<br/>1–2 semanas<br/>converter no celular"]
    F1 --> F2["Fase 2 · SEO<br/>2–3 semanas<br/>landing pages e slugs"]
    F2 --> F4["Fase 4 · Retenção<br/>depois das Fases 0–2<br/>visitas recorrentes"]
    F2 -.-> F3["Fase 3 · Scrapers e novas fontes<br/>contínuo, começando junto com a Fase 2"]
```

As Fases 0, 1 e 2 seguem em sequência. A Fase 3 roda em paralelo a partir da Fase 2, e a Fase 4 fecha o ciclo.

## Fase 0: arrumar a base (1–2 semanas)

Estes problemas já prejudicam o tráfego atual e reduzem o efeito de tudo que vier depois.

- [ ] **Expiração das vagas.** Cada scraper informa as URLs vistas e o backend grava `last_seen_at`. Vaga ausente por 2 ou 3 execuções é fechada. Vaga fechada responde 410 ou mostra "vaga encerrada" com vagas parecidas e `noindex`.
- [ ] **XSS no JSON-LD.** Escapar `<` em `JobPostingSchema.astro` (`replace(/</g, '\\u003c')`).
- [ ] **Descrição visível na página da vaga**, sanitizada. Hoje ela só existe no JSON-LD, o que viola a política de dados estruturados do Google.
- [ ] **Ingest com savepoint** (`begin_nested`) para uma duplicata não desfazer o lote inteiro.
- [ ] **Repassar todos os campos** no ETL e no sync: `deadline`, `benefits`, `requirements`, `is_pcd`, `contract_type`, `duration_months`, `salary_*`, `source_name`.
- [ ] **Rate limit pelo IP real** e sitemap sem dezenas de chamadas paralelas. Depois, commit e deploy das correções de sitemap e canonical e reenvio do sitemap no Search Console.
- [ ] **Status HTTP corretos:** 404/410 para vaga inexistente ou encerrada, 503 para erro do backend, no lugar do redirect 302 para `/404`.
- [ ] **Remover código morto:** extractor e matcher LLM, plataformas secundárias quebradas, tabelas `users` e `tracked_jobs`, configs não usadas.
- [ ] **Higiene:** corrigir a migration `0002_pg.py` duplicada e trocar os defaults `changeme` do compose por variáveis obrigatórias.

**Métrica:** percentual de vagas ativas que ainda estão abertas na origem e erros no relatório de Vagas do Search Console.

## Fase 1: a página da vaga no celular (1–2 semanas)

Quase todo visitante chega nesta página, então cada melhoria nela afeta o site inteiro.

- [ ] **Botão "Candidatar-se" fixo no rodapé** no mobile. Título, empresa, cidade, bolsa e modalidade visíveis sem rolar.
- [ ] **Descrição formatada**, com seções, listas e "ver mais" quando for longa.
- [ ] **Vagas parecidas** (mesma área ou cidade) no fim da página e na página de vaga encerrada: mais páginas por visita e links internos.
- [ ] **Breadcrumb com links reais** (Vagas › TI › São Paulo), apontando para as landing pages da Fase 2.
- [ ] **Core Web Vitals:** trocar a fonte Material Symbols por SVG inline, reservar espaço para o logo (CLS) e medir com PageSpeed Insights mobile.
- [ ] **Compartilhar no WhatsApp** com `navigator.share`.
- [ ] **Schema JobPosting completo:** `validThrough`, `baseSalary`, `addressLocality`/`addressRegion` separados, `jobLocationType: TELECOMMUTE` para vagas remotas, `identifier` e logo real (sem `via.placeholder`).
- [ ] **Vaga sem cidade** deixa de ser rotulada como "Remoto".

**Métrica:** CTR e posição média de `/vagas/*` no Search Console, Core Web Vitals mobile e páginas por sessão no Umami.

## Fase 2: mais páginas indexáveis (2–3 semanas)

Hoje só a vaga individual ranqueia. Faltam páginas para buscas como "estágio TI São Paulo" ou "estágio remoto direito".

- [ ] **Landing pages por área, cidade e modalidade:** `/estagio/ti`, `/estagio/sao-paulo`, `/estagio/ti/sao-paulo`, `/estagio/remoto`. Só gerar combinações com um mínimo de vagas ativas, para não criar páginas finas. Cada uma com título, H1, texto curto, contagem e lista, e todas no sitemap.
- [ ] **Slug na URL da vaga** (`/vagas/estagio-ti-empresa-<id>`), com 301 da URL antiga.
- [ ] **Páginas por empresa** (`/empresa/<slug>`) para buscas como "estágio Itaú".
- [ ] **Priorizar pelo Search Console:** criar primeiro as combinações das consultas que já aparecem, começando pelas de posição 8–20.
- [ ] **Corrigir os filtros da listagem:** enviar `area`, remover `type` e `company` (ignorados pelo backend), ordenar no backend em vez de só na página atual e validar `page`.

**Métrica:** páginas indexadas, impressões de consultas novas e cliques em páginas fora de `/vagas/<id>`.

## Fase 3: scrapers e novas plataformas (contínuo, a partir da Fase 2)

Mais vagas novas por dia significam mais páginas indexadas e mais presença no Google Jobs. Antes de adicionar fontes, a estrutura precisa aguentar o crescimento.

**Refatoração:**

- [ ] Interface única `fetch → parse → validate` e um registro de scrapers; o `etl.py` só percorre o registro.
- [ ] Métricas por fonte em cada execução (brutas, válidas, novas, erros) e alerta quando uma fonte vem zerada.
- [ ] Concorrência limitada por fonte (`Semaphore`) e enriquecimento só das URLs novas.
- [ ] Dedup fuzzy mais restrito (só dentro da mesma fonte ou com limiar maior).
- [ ] Checagem de expiração sem tratar 403 como vaga encerrada.
- [ ] Trava contra execuções paralelas do ETL e um único `sync_to_backend` por execução.
- [ ] Testes com fixtures de respostas reais para cada scraper.

**Fontes candidatas** (conferir termos de uso e `robots.txt` antes de cada uma):

| Prioridade | Fonte | Motivo |
| --- | --- | --- |
| Alta | CIEE, NUBE, IEL, Super Estágios | Agentes de integração com grande volume de estágio |
| Alta | Solides (Vagas), InHire, Quickin, Recrutei, Pandapé | ATS brasileiros com páginas públicas, geralmente com JSON |
| Média | Lever, Greenhouse, Workable, SmartRecruiters | APIs públicas por empresa; manter uma lista de empresas com estágio no Brasil |
| Média | Vagas.com.br (refeito sem LLM), 99jobs, Programathor, Coodesh | Nichos de tecnologia e jovens |
| Evitar | LinkedIn, Indeed, Catho | Termos de uso proíbem scraping e há bloqueio ativo |

**Métrica:** vagas novas por dia (hoje entre 0 e 16 por execução), fontes ativas e percentual de vagas com cidade, bolsa e prazo preenchidos.

## Fase 4: fazer o visitante voltar (depois das Fases 0–2)

O tráfego de busca traz o primeiro acesso. A recorrência vem de avisar o visitante quando surgem vagas do seu interesse.

- [ ] **Alertas de vagas** por área e cidade, por e-mail semanal ou canal no Telegram/WhatsApp.
- [ ] **Post automático das vagas novas** em canais (Telegram, X, página no LinkedIn).
- [ ] **Tracker mais visível** depois de "Salvar vaga", ligado ao alerta.

## Acompanhamento

Revisão quinzenal dos mesmos indicadores, comparados com o ponto de partida do Contexto.

| Fonte | Indicador |
| --- | --- |
| Search Console | Cliques, impressões, CTR e posição média |
| Search Console | Páginas indexadas e erros/avisos do relatório de Vagas |
| PageSpeed / Search Console | Core Web Vitals mobile |
| Umami | Páginas por sessão e cliques em "Candidatar-se" |
| Banco | Vagas ativas, vagas novas por dia e vagas por fonte |
