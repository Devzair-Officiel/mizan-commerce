'use client';

import { useParams } from 'next/navigation';
import { useTranslations } from 'next-intl';
import { TopBar } from '@/components/layout/TopBar';
import { FeatureGate } from '@/components/subscription/FeatureGate';
import { DraftGate } from '@/components/invoices/editor/DraftGate';
import { DocumentPreviewScreen } from '@/components/invoices/preview/DocumentPreviewScreen';
import { useBackOr } from '@/lib/hooks/useBackOr';
import { useQuote } from '@/lib/hooks/useQuotes';

export default function QuotePreviewPage() {
  const { id } = useParams<{ id: string }>();
  const t = useTranslations('invoices.preview');
  const te = useTranslations('invoices.editor');
  const back = useBackOr(`/quotes/${id}/edit`);
  const { data: quote, isLoading } = useQuote(id);
  // Hors formule, le brouillon ne s'envoie plus : la carte de mise à niveau remplace l'aperçu.
  return <FeatureGate feature="quotes" title={t('title', { doc: 'quote' })} back><div className="mx-auto w-full max-w-280">
    {quote
      ? <DraftGate key={quote.id} kind="quote" draft={quote}><DocumentPreviewScreen kind="quote" draft={quote} /></DraftGate>
      : <><TopBar title={t('title', { doc: 'quote' })} back backLabel={t('back')} onBack={back} hideSearch />
        {isLoading
          ? <div className="mx-4 h-96 animate-pulse rounded-2xl bg-muted" />
          : <p role="alert" className="p-4 text-sm text-destructive">{te('not_found', { doc: 'quote' })}</p>}</>}
  </div></FeatureGate>;
}
