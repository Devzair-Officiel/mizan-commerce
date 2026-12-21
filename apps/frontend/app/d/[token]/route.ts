import { NextRequest, NextResponse } from 'next/server';
import { getLocale, getTranslations } from 'next-intl/server';
import { getDirection, isLocale } from '@/i18n/locales';
import { clientIpHeaders } from '@/lib/client-ip';

/**
 * Lien de partage d'une facture ou d'un devis (lot 11) : `/d/<jeton>` ouvre le PDF sans compte. Le
 * backend est appelé côté serveur, avec l'adresse du visiteur (limite par IP). Lien inconnu, expiré ou
 * désactivé : une page neutre, qui ne nomme ni le commerce ni le document. Rien n'est indexé ni mis en
 * cache, aucune adresse n'est transmise par un lien du PDF.
 */

const API_BASE = process.env.API_URL ?? 'http://backend:8000/api';
/** `secrets.token_urlsafe(32)` : 43 caractères ; tout autre chemin est refusé sans appeler le backend. */
const TOKEN = /^[A-Za-z0-9_-]{16,128}$/;
const PRIVATE_HEADERS = {
  'Cache-Control': 'private, no-store',
  'X-Robots-Tag': 'noindex, nofollow',
  'Referrer-Policy': 'no-referrer',
  'X-Content-Type-Options': 'nosniff',
};

type Failure = 'not_found' | 'throttled' | 'unavailable';
const STATUS: Record<Failure, number> = { not_found: 404, throttled: 429, unavailable: 502 };

const escape = (text: string) => text.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

/** Page autonome (ni mise en page de l'application, ni script), aux couleurs du système. */
async function failurePage(method: string, failure: Failure, retryAfter: string | null): Promise<NextResponse> {
  const t = await getTranslations('public_document');
  const locale = await getLocale();
  const dir = isLocale(locale) ? getDirection(locale) : 'ltr';
  const html = `<!doctype html><html lang="${escape(locale)}" dir="${dir}"><head><meta charset="utf-8">`
    + '<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="robots" content="noindex, nofollow">'
    + `<title>${escape(t('title', { failure }))}</title>`
    + '<style>:root{color-scheme:light dark}body{margin:0;min-height:100vh;min-height:100dvh;display:grid;place-items:center;'
    + 'font-family:system-ui,sans-serif;line-height:1.5}main{max-width:28rem;padding:1.5rem;text-align:center}'
    + 'h1{font-size:1.25rem;margin:0 0 .5rem}p{margin:0;opacity:.75}</style></head>'
    + `<body><main><h1>${escape(t('title', { failure }))}</h1><p>${escape(t('body', { failure }))}</p></main></body></html>`;
  const headers = new Headers({ ...PRIVATE_HEADERS, 'Content-Type': 'text/html; charset=utf-8' });
  if (retryAfter) headers.set('Retry-After', retryAfter);
  return new NextResponse(method === 'HEAD' ? null : html, { status: STATUS[failure], headers });
}

async function sharedDocument(req: NextRequest, token: string): Promise<NextResponse> {
  if (!TOKEN.test(token)) return failurePage(req.method, 'not_found', null);
  let res: Response;
  try {
    res = await fetch(`${API_BASE}/public/documents/${encodeURIComponent(token)}/pdf/`, {
      method: req.method, headers: clientIpHeaders(req.headers), cache: 'no-store',
    });
  } catch {
    return failurePage(req.method, 'unavailable', null);
  }
  if (!res.ok || !res.headers.get('content-type')?.startsWith('application/pdf')) {
    // Corps d'erreur court, lu jusqu'au bout : `body.cancel()` ne rend pas la main sur une réponse d'undici.
    await res.arrayBuffer().catch(() => null);
    const failure: Failure = res.status === 404 ? 'not_found' : res.status === 429 ? 'throttled' : 'unavailable';
    return failurePage(req.method, failure, res.headers.get('retry-after'));
  }
  const headers = new Headers({ ...PRIVATE_HEADERS, 'Content-Type': 'application/pdf' });
  const disposition = res.headers.get('content-disposition');
  if (disposition) headers.set('Content-Disposition', disposition);
  const length = res.headers.get('content-length');
  if (length) headers.set('Content-Length', length);
  return new NextResponse(req.method === 'HEAD' ? null : res.body, { status: 200, headers });
}

export async function GET(req: NextRequest, { params }: { params: Promise<{ token: string }> }) {
  return sharedDocument(req, (await params).token);
}
export async function HEAD(req: NextRequest, { params }: { params: Promise<{ token: string }> }) {
  return sharedDocument(req, (await params).token);
}
