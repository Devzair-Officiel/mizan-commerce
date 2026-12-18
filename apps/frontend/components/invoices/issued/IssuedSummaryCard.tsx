'use client';

import { useTranslations } from 'next-intl';
import { OrderNumber } from '@/components/orders/OrderNumber';
import { useFormatMoney } from '@/lib/hooks/useFormat';

/** Ce que l'écran « émis » lit d'une facture ou d'un devis : les deux types le fournissent. */
export interface IssuedDocument {
  id: string;
  number: string;
  buyer_name: string;
  total_ttc: string;
  currency: string;
}

/** Numéro, client et total du document qui vient d'être émis ou envoyé. */
export function IssuedSummaryCard({ document }: { document: IssuedDocument }) {
  const t = useTranslations('invoices.issued');
  const money = useFormatMoney();
  return <dl data-issued-summary className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 rounded-2xl border border-border bg-card p-4 text-sm">
    <dt className="text-muted-foreground">{t('number')}</dt>
    <dd className="text-end font-semibold"><OrderNumber>{document.number}</OrderNumber></dd>
    <dt className="text-muted-foreground">{t('customer')}</dt>
    <dd className="min-w-0 text-end break-words">{document.buyer_name || '—'}</dd>
    <dt className="text-muted-foreground">{t('total')}</dt>
    <dd className="text-end font-semibold tabular-nums">{money(document.total_ttc, document.currency)}</dd>
  </dl>;
}
