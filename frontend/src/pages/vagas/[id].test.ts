import { describe, it, expect, vi, beforeEach } from "vitest";
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import JobDetailPage from "./[id].astro";
import { jobParam, jobPath } from "../../lib/jobUrl";

const ID = "16759109-5fba-4c84-8263-e6dd04585539";

vi.mock("../../lib/api", () => ({
  fetchJob: vi.fn(),
  fetchJobs: vi.fn(),
  fetchFacets: vi.fn(() => Promise.reject(new Error("sem facetas"))),
  fetchCompanies: vi.fn(() => Promise.reject(new Error("sem empresas"))),
  getClientIp: vi.fn(() => "203.0.113.7"),
}));

import { fetchCompanies, fetchFacets, fetchJob, fetchJobs } from "../../lib/api";
const mockFetchCompanies = vi.mocked(fetchCompanies);
const mockFetchFacets = vi.mocked(fetchFacets);
const mockFetchJob = vi.mocked(fetchJob);
const mockFetchJobs = vi.mocked(fetchJobs);

const BASE_JOB = {
  id: ID,
  title: "Estágio em Desenvolvimento de Software",
  company: "Tech Start",
  location: "São Paulo, SP",
  modality: "HYBRID",
  area: "TI_SOFTWARE",
  description: "<p>Venha programar conosco</p>",
  salary: "R$ 2,200.00",
  company_logo: "https://exemplo.com/logo.png",
  source_url: "https://gupy.io/vaga/123",
  source_name: "Gupy",
  posted_at: "2026-08-10T10:00:00Z",
  is_new: true,
  is_active: true,
};

const SIMILAR = [
  { ...BASE_JOB, title: "A própria vaga" },
  { ...BASE_JOB, id: "sim-1", title: "Estágio em Front-end", company: "Nuvem Sistemas" },
  { ...BASE_JOB, id: "sim-2", title: "Estágio em Back-end", company: "Banco Horizonte" },
];

async function render(job: Record<string, unknown> = BASE_JOB, similar: unknown[] = SIMILAR, url?: string) {
  mockFetchJob.mockResolvedValue(job as never);
  mockFetchJobs.mockResolvedValue({ items: similar, total: similar.length, skip: 0, limit: 7 } as never);
  const container = await AstroContainer.create();
  const response = await container.renderToResponse(JobDetailPage, {
    params: { id: jobParam(job as never) },
    ...(url ? { request: new Request(url) } : {}),
  });
  return { response, html: await response.text() };
}

function jsonLd(html: string, type: string) {
  const blocks = [...html.matchAll(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/g)];
  return blocks.map((b) => JSON.parse(b[1])).find((s) => s["@type"] === type);
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe("Vagas [id] Page", () => {
  it("renders the 'Salvar no Tracker' button with proper data attributes", async () => {
    const { html } = await render();

    expect(html).toContain('id="save-tracker-btn"');
    expect(html).toContain("Salvar no Tracker");
    expect(html).toContain('data-job-title="Estágio em Desenvolvimento de Software"');
    expect(html).toContain('data-job-company="Tech Start"');
  });

  it("renders the Tracker toast with link to /tracker and close button", async () => {
    const { html } = await render();

    expect(html).toContain('id="tracker-toast"');
    expect(html).toContain("Vaga salva no Tracker!");
    expect(html).toContain('href="/tracker"');
    expect(html).toContain("Ver no Tracker");
    expect(html).toContain('id="tracker-toast-dismiss-x"');
  });

  it("forwards the visitor IP to the backend", async () => {
    await render();
    expect(mockFetchJob).toHaveBeenCalledWith(ID, "203.0.113.7");
    expect(mockFetchJobs).toHaveBeenCalledWith(expect.any(String), "203.0.113.7");
  });

  it("shows salary, modality, location and posted date above the fold", async () => {
    const { html } = await render();

    expect(html).toContain("Bolsa");
    expect(html).toMatch(/R\$\s2\.200/);
    expect(html).toContain("Híbrido");
    expect(html).toContain("São Paulo, SP");
    expect(html).toContain("Publicada");
    expect(html).toContain("Vaga original na Gupy");
  });

  it("has a fixed mobile apply bar with save and share", async () => {
    const { html } = await render();

    expect(html).toContain('id="mobile-apply-bar"');
    expect(html).toContain('id="apply-btn-mobile"');
    expect(html).toContain('href="https://gupy.io/vaga/123"');
    expect(html).toContain('aria-label="Compartilhar vaga"');
    expect(html.match(/data-save-tracker/g)?.length).toBe(2);
    expect(html).toContain("Você será levado para a Gupy");
  });

  it("does not load the Material Symbols font", async () => {
    const { html } = await render();
    expect(html).not.toContain("Material+Symbols");
    expect(html).not.toContain("material-symbols-outlined");
  });

  it("shows the job description on the page", async () => {
    const { response, html } = await render();

    expect(response.status).toBe(200);
    expect(html).toContain("Descrição da vaga");
    expect(html).toContain("<p>Venha programar conosco</p>");
    expect(html).not.toContain('name="robots"');
    expect(html).not.toContain('id="description-toggle"');
  });

  it("collapses long descriptions behind 'Ver descrição completa'", async () => {
    const { html } = await render({ ...BASE_JOB, description: `<p>${"Texto longo da vaga. ".repeat(80)}</p>` });

    expect(html).toContain('id="description-toggle"');
    expect(html).toContain("Ver descrição completa");
    expect(html).toMatch(/description-content[^"]*is-collapsed/);
  });

  it("does not label a job without city as 'Remoto' unless it is remote", async () => {
    const { html } = await render({ ...BASE_JOB, location: null, modality: "ONSITE" }, []);
    expect(html).not.toContain(">Remoto<");
    expect(html).not.toMatch(/<dt[^>]*>Local<\/dt>/);

    const remote = await render({ ...BASE_JOB, location: null, modality: "REMOTE" }, []);
    expect(remote.html).toMatch(/<dd[^>]*>Remoto<\/dd>/);
  });

  it("lists similar jobs from the same area and city, without the current job", async () => {
    const { html } = await render();

    const firstCall = mockFetchJobs.mock.calls[0][0];
    expect(firstCall).toContain("area=TI_SOFTWARE");
    expect(firstCall).toContain("location=S%C3%A3o+Paulo%2C+SP");
    expect(html).toContain("Vagas parecidas em São Paulo");
    expect(html).toContain(`href="${jobPath(SIMILAR[1])}"`);
    expect(html).toContain(`href="${jobPath(SIMILAR[2])}"`);
    expect(html).not.toContain(`href="${jobPath(SIMILAR[0])}"`);
    expect(html).toContain("Ver todas as vagas de TI &amp; Software em São Paulo");
  });

  it("broadens the similar search to the area when the city has few jobs", async () => {
    await render(BASE_JOB, [SIMILAR[1]]);

    expect(mockFetchJobs).toHaveBeenCalledTimes(2);
    expect(mockFetchJobs.mock.calls[1][0]).toContain("area=TI_SOFTWARE");
    expect(mockFetchJobs.mock.calls[1][0]).not.toContain("location=");
  });

  it("still renders when the similar jobs request fails", async () => {
    mockFetchJob.mockResolvedValue(BASE_JOB as never);
    mockFetchJobs.mockRejectedValue(new Error("Backend 500"));
    vi.spyOn(console, "error").mockImplementation(() => {});
    const container = await AstroContainer.create();
    const response = await container.renderToResponse(JobDetailPage, { params: { id: jobParam(BASE_JOB) } });

    expect(response.status).toBe(200);
    expect(await response.text()).not.toContain('id="similar-title"');
  });

  it("keeps the company initials ready for when the logo fails to load", async () => {
    const { html } = await render();
    expect(html).toContain("data-job-logo");
    expect(html).toMatch(/<div[^>]*data-job-logo-initials[^>]*\shidden[\s>=]/);
    expect(html).toContain(">TE</span>");

    const noLogo = await render({ ...BASE_JOB, company_logo: null }, []);
    expect(noLogo.html).not.toMatch(/<img[^>]*data-job-logo/);
    expect(noLogo.html).not.toMatch(/<div[^>]*data-job-logo-initials[^>]*\shidden[\s>=]/);
  });

  it("does not repeat 'Remoto' as both modality and location", async () => {
    const { html } = await render({ ...BASE_JOB, location: "Remoto", modality: "REMOTE", salary: null }, []);
    expect(html).not.toMatch(/<dt[^>]*>Local<\/dt>/);
    // 3 fatos (sem bolsa): o último ocupa a linha inteira
    expect(html.match(/<dt/g)?.length).toBe(2);
  });

  it("stretches the last fact card when the count is odd", async () => {
    const { html } = await render({ ...BASE_JOB, salary: null }, []);
    expect(html.match(/<dt/g)?.length).toBe(3);
    expect(html.match(/col-span-2/g)?.length).toBe(1);
  });

  it("suggests other remote jobs for a remote job without specific area", async () => {
    const { html } = await render({ ...BASE_JOB, area: "PROGRAMA_ESTAGIO", location: "Remoto", modality: "REMOTE" });
    expect(mockFetchJobs.mock.calls[0][0]).toContain("modality=REMOTE");
    expect(html).toContain("Outras vagas remotas");
    expect(html).toContain('href="/vagas?modality=REMOTE"');
  });

  it("does not call city-only suggestions 'parecidas' and broadens to the state", async () => {
    const { html } = await render({ ...BASE_JOB, area: "OUTROS", location: "Sapucaia do Sul, RS" }, [SIMILAR[1]]);
    expect(mockFetchJobs.mock.calls[0][0]).toContain("location=Sapucaia+do+Sul%2C+RS");
    expect(mockFetchJobs.mock.calls[1][0]).toContain("location=%2C+RS");
    expect(html).toContain("Outras vagas na região");
    expect(html).toContain('href="/vagas?location=%2C+RS"');
    expect(html).toContain("Ver vagas em todo o RS");
    expect(html).not.toMatch(/id="similar-title"[^>]*>Vagas parecidas/);
  });

  it("keeps the toast readable on phones (no theme-colliding max-w-sm)", async () => {
    const { html } = await render();
    const toast = html.match(/id="tracker-toast"[^>]*class="([^"]*)"/)?.[1] ?? html.match(/class="([^"]*)"[^>]*id="tracker-toast"/)?.[1];
    expect(toast).toBeDefined();
    expect(toast).not.toMatch(/\bmax-w-(sm|md|lg|xs|xl)\b/);
  });

  it("renders a breadcrumb with real links to area and city listings", async () => {
    const { html } = await render();

    expect(html).toContain('href="/vagas?area=TI_SOFTWARE"');
    expect(html).toContain('href="/vagas?area=TI_SOFTWARE&amp;location=S%C3%A3o+Paulo%2C+SP"');
    const crumbs = jsonLd(html, "BreadcrumbList");
    expect(crumbs.itemListElement.map((i: { name: string }) => i.name)).toEqual([
      "Início", "Vagas", "TI & Software", "São Paulo",
    ]);
  });

  it("points breadcrumb and 'see all' to landing pages when they exist", async () => {
    mockFetchFacets.mockResolvedValueOnce([
      { area: "TI_SOFTWARE", location: "São Paulo, SP", modality: "HYBRID", count: 12 },
    ] as never);
    const { html } = await render();

    expect(html).toContain('href="/estagio/ti"');
    expect(html).toContain('href="/estagio/ti/sao-paulo-sp"');
    expect(html).not.toContain('href="/vagas?area=TI_SOFTWARE"');
    const crumbs = jsonLd(html, "BreadcrumbList");
    expect(crumbs.itemListElement[3].item).toBe("https://estagio.io/estagio/ti/sao-paulo-sp");
  });

  it("links the company name to its page when it has enough jobs", async () => {
    mockFetchCompanies.mockResolvedValueOnce([{ company: "Tech Start", count: 3 }] as never);
    const { html } = await render();
    expect(html).toMatch(/<a href="\/empresa\/tech-start"[^>]*data-company-link/);
  });

  it("keeps the company name as text without a company page", async () => {
    const { html } = await render();
    expect(html).not.toContain("data-company-link");
  });

  it("skips generic areas in the breadcrumb", async () => {
    const { html } = await render({ ...BASE_JOB, area: "OUTROS" });
    expect(html).not.toContain("area=OUTROS");
  });

  it("builds a complete JobPosting schema", async () => {
    const { html } = await render({ ...BASE_JOB, deadline: "2026-12-15T23:59:00Z" });
    const schema = jsonLd(html, "JobPosting");

    expect(schema.jobLocation.address.addressLocality).toBe("São Paulo");
    expect(schema.jobLocation.address.addressRegion).toBe("SP");
    expect(schema.baseSalary.currency).toBe("BRL");
    expect(schema.baseSalary.value.value).toBe(2200);
    expect(schema.baseSalary.value.unitText).toBe("MONTH");
    expect(schema.validThrough).toBe("2026-12-15T23:59:00Z");
    expect(schema.identifier.value).toBe(ID);
    expect(schema.directApply).toBe(false);
    expect(schema.hiringOrganization.logo).toBe("https://exemplo.com/logo.png");
    expect(html).toContain("até 15/12");
  });

  it("uses an absolute URL for self-hosted logos in the schema", async () => {
    const logo = `/logos/${"a".repeat(32)}.jpg`;
    const { html } = await render({ ...BASE_JOB, company_logo: logo });
    expect(jsonLd(html, "JobPosting").hiringOrganization.logo).toBe(`https://estagio.io${logo}`);
    expect(html).toContain(`src="${logo}"`);
  });

  it("marks remote jobs as TELECOMMUTE in the schema", async () => {
    const { html } = await render({ ...BASE_JOB, modality: "REMOTE", location: "Remoto" });
    const schema = jsonLd(html, "JobPosting");

    expect(schema.jobLocationType).toBe("TELECOMMUTE");
    expect(schema.applicantLocationRequirements.name).toBe("BR");
    expect(schema.jobLocation).toBeUndefined();
  });

  it("sanitizes the description and escapes it inside JSON-LD", async () => {
    const { html } = await render({
      ...BASE_JOB,
      description: '<p>Ok</p><img src=x onerror="alert(1)"></script><script>alert(2)</script>',
    });

    expect(html).not.toContain("alert(2)</script>");
    expect(html).not.toContain("onerror");
    const raw = html.match(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/);
    expect(raw).not.toBeNull();
    expect(raw![1]).not.toContain("<");
    expect(JSON.parse(raw![1]).description).toContain("<p>Ok</p>");
  });

  it("returns 410 with noindex and open similar jobs for a closed job", async () => {
    const { response, html } = await render({ ...BASE_JOB, is_active: false });

    expect(response.status).toBe(410);
    expect(html).toContain("Esta vaga foi encerrada");
    expect(html).toContain('<meta name="robots" content="noindex, follow">');
    expect(html).not.toContain("application/ld+json");
    expect(html).not.toContain('id="save-tracker-btn"');
    expect(html).not.toContain('id="mobile-apply-bar"');
    expect(html).toContain("Vagas abertas parecidas");
    expect(html).toContain(`href="${jobPath(SIMILAR[1])}"`);
  });

  it.each([
    ["old UUID-only URL", ID],
    ["outdated slug", `titulo-antigo-${ID}`],
  ])("redirects the %s to the current slug with 301, keeping the query", async (_label, param) => {
    mockFetchJob.mockResolvedValue(BASE_JOB as never);
    mockFetchJobs.mockResolvedValue({ items: [], total: 0, skip: 0, limit: 7 } as never);
    const container = await AstroContainer.create();
    const response = await container.renderToResponse(JobDetailPage, {
      params: { id: param },
      request: new Request(`https://estagio.io/vagas/${param}?page=2`),
    });

    expect(mockFetchJob).toHaveBeenCalledWith(ID, "203.0.113.7");
    expect(response.status).toBe(301);
    expect(response.headers.get("Location")).toBe(
      `/vagas/estagio-em-desenvolvimento-de-software-tech-start-${ID}?page=2`,
    );
  });

  it("serves the current slug URL without redirect", async () => {
    const { response } = await render();
    expect(response.status).toBe(200);
  });

  it("returns 404 when the job does not exist", async () => {
    mockFetchJob.mockRejectedValue(new Error("Backend 404"));
    const container = await AstroContainer.create();
    const response = await container.renderToResponse(JobDetailPage, { params: { id: "x" } });
    const html = await response.text();

    expect(response.status).toBe(404);
    expect(html).toContain("Vaga não encontrada");
    expect(html).toContain('content="noindex, follow"');
    expect(html).toContain('href="/vagas"');
    expect(mockFetchJobs).not.toHaveBeenCalled();
  });

  it("returns 404 for a malformed id (backend 422)", async () => {
    mockFetchJob.mockRejectedValue(new Error("Backend 422"));
    const container = await AstroContainer.create();
    const response = await container.renderToResponse(JobDetailPage, { params: { id: "nao-e-uuid" } });

    expect(response.status).toBe(404);
  });

  it("returns 503 with Retry-After when the backend fails", async () => {
    mockFetchJob.mockRejectedValue(new Error("Backend 500"));
    vi.spyOn(console, "error").mockImplementation(() => {});
    const container = await AstroContainer.create();
    const response = await container.renderToResponse(JobDetailPage, { params: { id: "x" } });
    const html = await response.text();

    expect(response.status).toBe(503);
    expect(response.headers.get("Retry-After")).toBe("120");
    expect(html).toContain("Não foi possível carregar a vaga");
  });
});
