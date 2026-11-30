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

- [X] **Expiração das vagas.** Backend grava `last_seen_at` e o scraper reconcilia a Cia de Estágios (vaga ausente por 72h é fechada). A checagem diária cobre todas as vagas ativas do backend e lê o `job.status` das páginas da Gupy (`frozen` = encerrada). Vaga fechada responde 410 com `noindex`.
- [X] **XSS no JSON-LD.** `<` escapado em `JobPostingSchema.astro`.
- [X] **Descrição visível na página da vaga**, sanitizada, e a mesma usada no JSON-LD.
- [X] **Ingest com savepoint** (`begin_nested`).
- [X] **Repassar todos os campos** no ETL e no sync, incluindo `source_name`.
- [X] **Rate limit pelo IP real** do visitante e sitemap com no máximo 4 requisições simultâneas. Correções de sitemap e canonical commitadas.
- [X] **Status HTTP corretos:** 404 (vaga inexistente ou id inválido), 410 (encerrada) e 503 com `Retry-After` (backend fora).
- [X] **Remover código morto:** extractor e matcher LLM, plataformas secundárias, tabelas `users` e `tracked_jobs`, configs de LLM.
- [X] **Higiene:** migration `0002_pg.py` corrigida e `ADMIN_*` obrigatórias no compose. Os defaults do Postgres no compose continuam como estavam.
- [X] **Validar o deploy:** migration `0004` aplicada, primeira reconciliação da Cia (cerca de 750 vagas fechadas) e checagem das 03:30.
- [X] **Reenviar o sitemap** no Search Console após o deploy.

**Métrica:** percentual de vagas ativas que ainda estão abertas na origem e erros no relatório de Vagas do Search Console.

## Fase 1: a página da vaga no celular (1–2 semanas)

Quase todo visitante chega nesta página, então cada melhoria nela afeta o site inteiro. Implementada localmente em 28/11/2026; falta commit, deploy e medir com PageSpeed.

- [x] **Botão "Candidatar-se" fixo no rodapé** no mobile, com salvar e compartilhar. Bolsa, modalidade, local e prazo (ou data de publicação) visíveis sem rolar.
- [x] **Descrição formatada**, com seções, listas e "Ver descrição completa" quando passa de 700 caracteres. O texto inteiro continua no HTML.
- [x] **Vagas parecidas** (mesma área e cidade, ampliando para só a área quando faltam) no fim da página e na página de vaga encerrada.
- [x] **Breadcrumb com links reais** (Vagas › Área › Cidade) e `BreadcrumbList` no JSON-LD. Por enquanto aponta para `/vagas?area=…&location=…`; na Fase 2 passa a apontar para as landing pages. O backend ignorava o filtro `area` e foi corrigido.
- [ ] **Core Web Vitals:** a página da vaga e o cabeçalho já usam SVG inline e não carregam mais a fonte Material Symbols; o logo tem espaço reservado. Falta migrar as demais páginas e medir com PageSpeed Insights mobile.
- [x] **Compartilhar** com `navigator.share` (abre WhatsApp e outros apps no celular); sem suporte, copia o link.
- [x] **Schema JobPosting completo:** `validThrough`, `baseSalary` (lido também do texto da bolsa, como "R$ 2,200.00" ou "R$ 1.570 - R$ 1.900"), `addressLocality`/`addressRegion` separados, `TELECOMMUTE` para remotas, `identifier`, `directApply` e logo real. Prazo e faixa salarial em centavos ainda vêm vazios das fontes.
- [x] **Vaga sem cidade** só aparece como "Remoto" quando a modalidade é remota.

**Métrica:** CTR e posição média de `/vagas/*` no Search Console, Core Web Vitals mobile e páginas por sessão no Umami.

## Fase 2: mais páginas indexáveis (2–3 semanas)

Hoje só a vaga individual ranqueia. Faltam páginas para buscas como "estágio TI São Paulo" ou "estágio remoto direito".

- [X] **Landing pages por área, cidade e modalidade:** `/estagio` (hub), `/estagio/ti`, `/estagio/sao-paulo-sp`, `/estagio/remoto`, `/estagio/ti/sao-paulo-sp` e `/estagio/ti/remoto`, geradas a partir de `GET /jobs/facets`. Só existem com 5 ou mais vagas ativas (abaixo disso, 404). Cada uma tem título com contagem, H1, texto curto, filtro de modalidade, paginação, links para páginas vizinhas e `BreadcrumbList`. Estão no sitemap (165 páginas com os dados locais), no rodapé e no breadcrumb da vaga.
- [X] **Sitemap em uma requisição** (`GET /jobs/sitemap`): paginar `/jobs` estourava o rate limit do IP do frontend com alguns milhares de vagas.
- [X] **Slug na URL da vaga:** `/vagas/<titulo>-<empresa>-<uuid>`. A vaga é buscada pelo UUID do fim; a URL antiga (`/vagas/<uuid>`) e slugs desatualizados respondem 301 para a atual, mantendo a query. Sitemap, cards e landing pages usam o slug.
- [X] **Páginas por empresa** (`/empresa/<slug>`) e índice `/empresa`, a partir de `GET /jobs/companies`. Existem com 2 ou mais vagas ativas (532 com os dados locais). O nome sai sem sufixo jurídico e sem enfeites da página de carreiras ("PIRELLI PNEUS LTDA" → Pirelli Pneus, "WEG - Estágio" → WEG), e grafias do mesmo slug viram uma página só. O nome da empresa na página da vaga leva para a página dela. O backend passou a aplicar o filtro `company`. Motivo: no Search Console, as consultas por empresa somam cerca de 18,7 mil das 26,7 mil impressões classificadas nos últimos 90 dias.
- [X] **Priorizar pelo Search Console** (dados de 29/08 a 26/11/2026, via API com `gcloud auth application-default`):
  - 2.728 cliques e 53 mil impressões em 90 dias, saindo de cerca de 5 para 686 cliques por semana. Quase tudo vem das páginas de vaga (2.848 com impressões).
  - Intenção das consultas: empresa (cerca de 18,7 mil impressões) muito à frente de área (cerca de 2,8 mil) e de cidade (cerca de 200).
  - Muitas buscas são por **curso** que hoje cai em "Outros": pedagogia, enfermagem, jornalismo, arquitetura, farmácia, psicologia, letras (posições 5–9).
- [X] **Landing pages por curso:** 24 cursos (pedagogia, enfermagem, farmácia, arquitetura, jornalismo, engenharias…) em `/estagio/<curso>`, `/estagio/<curso>/<cidade>` e `/estagio/<curso>/remoto`. A vaga é do curso quando o título cita o curso ou a descrição pede o curso ("cursando Pedagogia"); citação solta não conta. Os cursos são calculados na ingestão e gravados em `jobs.courses` (migration `0006`, que preenche as vagas existentes): calcular na consulta levava cerca de 45s. Com os dados locais, o sitemap foi de 165 para 289 landing pages.
- [X] **Corrigir os filtros da listagem:** `area` repassado (Fase 1), `company` aplicado no backend; filtro "Tipo de Estágio" removido (o backend não tinha esse dado); ordenação por empresa e título feita no backend sobre a lista inteira (antes ordenava só a página), com desempate por `id` para a paginação não repetir nem pular vagas de mesma data; `page`, `sort`, `modality` e `area` inválidos são ignorados em vez de virar erro; página além do fim responde 404. A ingestão passou a tirar espaços de título e empresa (migration `0007` limpou 220 empresas e 817 títulos).

**Métrica:** páginas indexadas, impressões de consultas novas e cliques em páginas fora de `/vagas/<id>`.

## Fase 3: scrapers e novas plataformas (contínuo, a partir da Fase 2)

Mais vagas novas por dia significam mais páginas indexadas e mais presença no Google Jobs. Antes de adicionar fontes, a estrutura precisa aguentar o crescimento.

**Refatoração:**

- [X] **Urgente: consertar Gupy e Eureca.** A Gupy passou a usar `portal.gupy.io/api/job-search/jobs` (cerca de 1.550 vagas por "estágio") e a Eureca, `/opportunities` (cerca de 50). A expiração da Eureca consulta a API de detalhe (`endApplying`), porque a página é SPA e sempre responde 200.
- [X] **Logos da Abler** vinham como link S3 assinado de 15 minutos. O scraper baixa o arquivo na coleta e o site serve em `/logos/<hash>.<ext>` (migration `0005`).
- [X] Abler: a coleta lê todas as páginas (cerca de 2.090 vagas, 515 válidas, antes 66) e a plataforma passou a ser reconciliada. A Eureca também. A reconciliação só roda quando a coleta da execução foi completa.
- [ ] Interface única `fetch → parse → validate` e um registro de scrapers; o `etl.py` só percorre o registro. Primeiro passo feito: todo scraper devolve `ScrapedJobs` (vagas + brutas + coleta completa).
- [X] Métricas por fonte em cada execução (brutas, válidas, novas, coleta completa, tempo, erro), gravadas em `scrape_runs` e expostas em `GET /stats` do scraper (com a chave de admin). Fonte zerada gera `FONTE ZERADA` em nível de erro no log. Falta um canal de alerta fora do log (e-mail ou Telegram).
- [X] Concorrência limitada por fonte (`Semaphore`) e enriquecimento só das URLs novas: a Gupy busca no máximo 8 páginas por vez e só das vagas que ainda não estão no banco (de cerca de 100s para 32s por execução).
- [ ] Dedup fuzzy mais restrito (só dentro da mesma fonte ou com limiar maior). Na última execução, 250 vagas da Gupy com URL nova foram descartadas como parecidas com vagas existentes; vale revisar se são duplicatas de fato.
- [ ] Abler: cerca de 60% das vagas vêm como "Empresa confidencial" e são descartadas pelo validador. Decidir se entram (o Google aceita, mas a página fica sem empresa).
- [X] Checagem de expiração sem tratar 403 como vaga encerrada.
- [X] Trava contra execuções paralelas do ETL e um único `sync_to_backend` por execução. Falha de um scraper não interrompe os demais.
- [ ] Testes com fixtures de respostas reais para cada scraper.

**Fontes candidatas** (conferir termos de uso e `robots.txt` antes de cada uma):

| Prioridade | Fonte                                                         | Motivo                                                                          |
| ---------- | ------------------------------------------------------------- | ------------------------------------------------------------------------------- |
| Alta       | CIEE, NUBE, IEL, Super Estágios                              | Agentes de integração com grande volume de estágio                           |
| Alta       | Solides (Vagas), InHire, Quickin, Recrutei, Pandapé          | ATS brasileiros com páginas públicas, geralmente com JSON                     |
| Média     | Lever, Greenhouse, Workable, SmartRecruiters                  | APIs públicas por empresa; manter uma lista de empresas com estágio no Brasil |
| Média     | Vagas.com.br (refeito sem LLM), 99jobs, Programathor, Coodesh | Nichos de tecnologia e jovens                                                   |
| Evitar     | LinkedIn, Indeed, Catho                                       | Termos de uso proíbem scraping e há bloqueio ativo                            |

**Métrica:** vagas novas por dia (hoje entre 0 e 16 por execução), fontes ativas e percentual de vagas com cidade, bolsa e prazo preenchidos.

## Fase 4: fazer o visitante voltar (depois das Fases 0–2)

O tráfego de busca traz o primeiro acesso. A recorrência vem de avisar o visitante quando surgem vagas do seu interesse.

- [ ] **Alertas de vagas** por área e cidade, por e-mail semanal ou canal no Telegram/WhatsApp.
- [ ] **Post automático das vagas novas** em canais (Telegram, X, página no LinkedIn).
- [ ] **Tracker mais visível** depois de "Salvar vaga", ligado ao alerta.

## Acompanhamento

Revisão quinzenal dos mesmos indicadores, comparados com o ponto de partida do Contexto.

| Fonte                      | Indicador                                                |
| -------------------------- | -------------------------------------------------------- |
| Search Console             | Cliques, impressões, CTR e posição média             |
| Search Console             | Páginas indexadas e erros/avisos do relatório de Vagas |
| PageSpeed / Search Console | Core Web Vitals mobile                                   |
| Umami                      | Páginas por sessão e cliques em "Candidatar-se"        |
| Banco                      | Vagas ativas, vagas novas por dia e vagas por fonte      |
