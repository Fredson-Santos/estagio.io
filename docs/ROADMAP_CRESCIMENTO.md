# Roadmap estagio.io — Crescimento de visitas

> Atualizado em 28/11/2026

## Contexto

O caminho mais curto para mais visitas é o Google. O visitante típico chega pelo celular, direto na página de uma vaga, vindo da busca orgânica ou do Google Jobs (URLs com `utm_campaign=google_jobs`). Por isso, qualidade, quantidade e atualização das páginas de vaga pesam mais que qualquer outra mudança.

Ponto de partida, pelo Search Console e pelo banco de produção (28/11/2026):

- 2.728 cliques e 53 mil impressões em 90 dias, com +217% nos últimos 28 dias.
- 4.571 vagas ativas, das quais cerca de 4.000 provavelmente já estão encerradas na origem.
- Entre 0 e 16 vagas novas por execução do ETL, que roda a cada 6h.
- O sitemap tinha só 3 URLs, e o canonical incluía `?page=` e `utm_*` (corrigidos e commitados em 28/11/2026).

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

Implementada e enviada para `dev` e `main` em 28/11/2026. Falta confirmar o deploy em produção e reenviar o sitemap no Search Console.

- [x] **Expiração das vagas.** Backend grava `last_seen_at` e o scraper reconcilia a Cia de Estágios (vaga ausente por 72h é fechada). A checagem diária cobre todas as vagas ativas do backend e lê o `job.status` das páginas da Gupy (`frozen` = encerrada). Vaga fechada responde 410 com `noindex`.
- [x] **XSS no JSON-LD.** `<` escapado em `JobPostingSchema.astro`.
- [x] **Descrição visível na página da vaga**, sanitizada, e a mesma usada no JSON-LD.
- [x] **Ingest com savepoint** (`begin_nested`).
- [x] **Repassar todos os campos** no ETL e no sync, incluindo `source_name`.
- [x] **Rate limit pelo IP real** do visitante e sitemap com no máximo 4 requisições simultâneas. Correções de sitemap e canonical commitadas.
- [x] **Status HTTP corretos:** 404 (vaga inexistente ou id inválido), 410 (encerrada) e 503 com `Retry-After` (backend fora).
- [x] **Remover código morto:** extractor e matcher LLM, plataformas secundárias, tabelas `users` e `tracked_jobs`, configs de LLM.
- [x] **Higiene:** migration `0002_pg.py` corrigida e `ADMIN_*` obrigatórias no compose. Os defaults do Postgres no compose continuam como estavam.
- [ ] **Validar o deploy:** migration `0004` aplicada, primeira reconciliação da Cia (cerca de 750 vagas fechadas) e checagem das 03:30.
- [ ] **Reenviar o sitemap** no Search Console após o deploy.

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

- [ ] **Urgente: consertar Gupy e Eureca.** A API do portal da Gupy responde 404 e a da Eureca passou a exigir login (401). As duas retornam 0 vagas em todas as execuções. Hoje só Cia de Estágios e Abler trazem vagas.
- [ ] Abler: a coleta para em 10 páginas (500 vagas). Ler até a última página para poder reconciliar a plataforma.
- [ ] Interface única `fetch → parse → validate` e um registro de scrapers; o `etl.py` só percorre o registro.
- [ ] Métricas por fonte em cada execução (brutas, válidas, novas, erros) e alerta quando uma fonte vem zerada. Hoje o ETL só registra um aviso no log.
- [ ] Concorrência limitada por fonte (`Semaphore`) e enriquecimento só das URLs novas.
- [ ] Dedup fuzzy mais restrito (só dentro da mesma fonte ou com limiar maior).
- [x] Checagem de expiração sem tratar 403 como vaga encerrada.
- [x] Trava contra execuções paralelas do ETL e um único `sync_to_backend` por execução. Falha de um scraper não interrompe os demais.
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
