'use client';

import { useTranslations } from 'next-intl';
import type { DraftKind } from '@/lib/hooks/useDocumentDrafts';
import { useDocumentPreview } from '@/lib/hooks/useDocumentPreview';

/** Format A4 : la place est réservée pendant le chargement. */
const PAGE = 'aspect-[210/297] w-full rounded-lg border border-border shadow-sm';

/**
 * Le document tel qu'il sera émis (facture) ou envoyé (devis), page par page : images du PDF produit
 * par le serveur, avec leur texte pour les lecteurs d'écran. Au-delà de 20 pages, la suite est signalée.
 */
export function PreviewPages({ kind, id }: { kind: DraftKind; id: string }) {
  const t = useTranslations('invoices.preview');
  const { data, isLoading, isError, refetch, isFetching } = useDocumentPreview(kind, id);
  if (isLoading) return <div className={`${PAGE} animate-pulse bg-muted`} role="status" aria-label={t('loading', { doc: kind })} />;
  if (isError || !data) return <div role="alert" className="flex flex-wrap items-center gap-3 rounded-2xl border border-border bg-card p-4 text-sm">
    <p className="min-w-0 flex-1">{t('load_error', { doc: kind })}</p>
    <button type="button" disabled={isFetching} onClick={() => void refetch()} className="min-h-11 font-semibold text-primary">{t('retry')}</button>
  </div>;
  const { pages, page_count: count } = data;
  return <div className="flex flex-col gap-4" data-preview-pages={count}>
    {pages.map((page, index) => <figure key={index} className="m-0 flex flex-col gap-1.5">
      {/* eslint-disable-next-line @next/next/no-img-element -- image du PDF reçue en ligne (data:), hors optimisation d'images */}
      <img src={page.image} width={page.width} height={page.height} alt={t('page_alt', { doc: kind, page: index + 1, count })}
        aria-describedby={`preview-page-text-${index}`} className={`${PAGE} h-auto bg-white`} />
      <figcaption className="text-center text-xs text-muted-foreground tabular-nums">{t('page', { page: index + 1, count })}</figcaption>
      <pre id={`preview-page-text-${index}`} className="sr-only" data-preview-text>{page.text}</pre>
    </figure>)}
    {count > pages.length && <p role="note" className="rounded-2xl border border-border bg-card p-4 text-sm text-muted-foreground">
      {t('truncated', { shown: pages.length, count })}
    </p>}
  </div>;
}
