import { describe, it, expect, vi, beforeEach } from "vitest";
import { experimental_AstroContainer as AstroContainer } from "astro/container";
import JobDetailPage from "./[id].astro";

vi.mock("../../lib/api", () => ({
  fetchJob: vi.fn(),
  getClientIp: vi.fn(() => "203.0.113.7"),
}));

import { fetchJob } from "../../lib/api";
const mockFetchJob = vi.mocked(fetchJob);

const BASE_JOB = {
  id: "job-abc-123",
  title: "Estágio em Desenvolvimento de Software",
  company: "Tech Start",
  location: "São Paulo, SP",
  modality: "REMOTE",
  area: "TI_SOFTWARE",
  description: "<p>Venha programar conosco</p>",
  salary: "R$ 3.000/mês",
  company_logo: "https://exemplo.com/logo.png",
  source_url: "https://gupy.io/vaga/123",
  source_name: "Gupy",
  posted_at: "2026-08-10T10:00:00Z",
  is_new: true,
  is_active: true,
};

async function render(job: Record<string, unknown> = BASE_JOB) {
  mockFetchJob.mockResolvedValue(job as never);
  const container = await AstroContainer.create();
  const response = await container.renderToResponse(JobDetailPage, {
    params: { id: "job-abc-123" },
  });
  return { response, html: await response.text() };
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe("Vagas [id] Page", () => {
  it("renders the 'Salvar no Tracker' button with proper data attributes and icons", async () => {
    const { html } = await render();

    expect(html).toContain('id="save-tracker-btn"');
    expect(html).toContain("Salvar no Tracker");
    expect(html).toContain("bookmark_add");
    expect(html).toContain('data-job-title="Estágio em Desenvolvimento de Software"');
    expect(html).toContain('data-job-company="Tech Start"');
  });

  it("renders the Tracker Toast popup with link to /tracker and close button", async () => {
    const { html } = await render();

    expect(html).toContain('id="tracker-toast"');
    expect(html).toContain("Vaga salva no Tracker!");
    expect(html).toContain('href="/tracker"');
    expect(html).toContain("Ver no Tracker");
    expect(html).toContain('id="tracker-toast-dismiss-x"');
  });

  it("forwards the visitor IP to the backend", async () => {
    await render();
    expect(mockFetchJob).toHaveBeenCalledWith("job-abc-123", "203.0.113.7");
  });

  it("shows the job description on the page", async () => {
    const { response, html } = await render();

    expect(response.status).toBe(200);
    expect(html).toContain("Descrição da vaga");
    expect(html).toContain("<p>Venha programar conosco</p>");
    expect(html).not.toContain('name="robots"');
  });

  it("sanitizes the description and escapes it inside JSON-LD", async () => {
    const { html } = await render({
      ...BASE_JOB,
      description: '<p>Ok</p><img src=x onerror="alert(1)"></script><script>alert(2)</script>',
    });

    // Não pode sobrar nenhuma tag script além das do próprio layout/página
    expect(html).not.toContain("alert(2)</script>");
    expect(html).not.toContain("onerror");
    const jsonLd = html.match(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/);
    expect(jsonLd).not.toBeNull();
    expect(jsonLd![1]).not.toContain("<");
    const schema = JSON.parse(jsonLd![1]);
    expect(schema.description).toContain("<p>Ok</p>");
  });

  it("returns 410 with noindex for a closed job", async () => {
    const { response, html } = await render({ ...BASE_JOB, is_active: false });

    expect(response.status).toBe(410);
    expect(html).toContain("Esta vaga foi encerrada");
    expect(html).toContain('<meta name="robots" content="noindex, follow">');
    expect(html).toContain('href="/vagas"');
    expect(html).not.toContain("application/ld+json");
    expect(html).not.toContain('id="save-tracker-btn"');
  });

  it("returns 404 when the job does not exist", async () => {
    mockFetchJob.mockRejectedValue(new Error("Backend 404"));
    const container = await AstroContainer.create();
    const response = await container.renderToResponse(JobDetailPage, { params: { id: "x" } });
    const html = await response.text();

    expect(response.status).toBe(404);
    expect(html).toContain("Vaga não encontrada");
    expect(html).toContain('content="noindex, follow"');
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
