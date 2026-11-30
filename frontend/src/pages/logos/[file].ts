import type { APIRoute } from 'astro';
import { getBackendUrl, getClientIp } from '../../lib/api';

export const prerender = false;

// O nome é o hash do conteúdo: o arquivo nunca muda (cache permanente no navegador e na CDN)
const FILE_RE = /^[0-9a-f]{32}\.(png|jpg|webp|gif)$/;

/** Logos de empresas hospedados pelo site (fontes cujo link de logo expira, como a Abler). */
export const GET: APIRoute = async ({ params, request }) => {
  const file = params.file ?? '';
  if (!FILE_RE.test(file)) return new Response(null, { status: 404 });

  const clientIp = getClientIp(request);
  try {
    const res = await fetch(`${getBackendUrl()}/api/v1/logos/${file}`, {
      headers: clientIp ? { 'X-Forwarded-For': clientIp } : {},
      signal: AbortSignal.timeout(5000),
    });
    if (!res.ok) return new Response(null, { status: res.status === 404 ? 404 : 502 });
    return new Response(await res.arrayBuffer(), {
      status: 200,
      headers: {
        'Content-Type': res.headers.get('content-type') ?? 'application/octet-stream',
        'Cache-Control': 'public, max-age=31536000, immutable',
        'X-Content-Type-Options': 'nosniff',
      },
    });
  } catch {
    return new Response(null, { status: 502 });
  }
};
