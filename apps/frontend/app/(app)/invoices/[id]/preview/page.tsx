'use client';

import { useParams } from 'next/navigation';
import { useTranslations } from 'next-intl';
import { TopBar } from '@/components/layout/TopBar';
import { DraftGate } from '@/components/invoices/editor/DraftGate';
import { DocumentPreviewScreen } from '@/components/invoices/preview/DocumentPreviewScreen';
import { useBackOr } from '@/lib/hooks/useBackOr';
import { useInvoice } from '@/lib/hooks/useInvoices';

export default function InvoicePreviewPage() {
  const { id } = useParams<{ id: string }>();
  const t = useTranslations('invoices.preview');
  const te = useTranslations('invoices.editor');
  const back = useBackOr(`/invoices/${id}/edit`);
  const { data: invoice, isLoading } = useInvoice(id);
  return <div className="mx-auto w-full max-w-280">
    {invoice
      ? <DraftGate key={invoice.id} kind="invoice" draft={invoice}><DocumentPreviewScreen kind="invoice" draft={invoice} /></DraftGate>
      : <><TopBar title={t('title', { doc: 'invoice' })} back backLabel={t('back')} onBack={back} hideSearch />
        {isLoading
          ? <div className="mx-4 h-96 animate-pulse rounded-2xl bg-muted" />
          : <p role="alert" className="p-4 text-sm text-destructive">{te('not_found', { doc: 'invoice' })}</p>}</>}
  </div>;
}
