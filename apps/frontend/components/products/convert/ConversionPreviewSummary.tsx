'use client';

import { useTranslations } from 'next-intl';
import { Info } from 'lucide-react';
import { useStockFormat } from '@/components/stock/useStockFormat';
import type { ConversionPlan } from '@/lib/hooks/useCommonStockConversion';
import { useFormatMoney } from '@/lib/hooks/useFormat';

interface ConversionPreviewSummaryProps {
  plan: ConversionPlan;
  currency: string;
}

/**
 * Aperçu du serveur : stock commun obtenu, valeurs d'achat et de vente actuelles des formats choisis ;
 * formats sans prix d'achat, dont le stock sera valorisé au prix proposé.
 */
export function ConversionPreviewSummary({ plan, currency }: ConversionPreviewSummaryProps) {
  const t = useTranslations('articles.convert');
  const { withUnit } = useStockFormat();
  const money = useFormatMoney();
  const unpriced = plan.lines.filter((line) => plan.unpriced_ids.includes(line.variant_id)).map((line) => line.packaging_name);

  return <section aria-live="polite" className="flex flex-col gap-3 rounded-2xl bg-muted/60 px-4 py-3">
    <dl className="grid grid-cols-[repeat(auto-fit,minmax(min(9rem,100%),1fr))] gap-3 text-sm">
      <div className="flex flex-col gap-0.5">
        <dt className="text-xs text-muted-foreground">{t('total')}</dt>
        <dd className="text-base font-semibold tabular-nums">{withUnit(plan.quantity, plan.unit)}</dd>
      </div>
      <div className="flex flex-col gap-0.5">
        <dt className="text-xs text-muted-foreground">{t('purchase_before')}</dt>
        <dd className="font-medium tabular-nums">{money(plan.purchase_value_before, currency)}</dd>
      </div>
      <div className="flex flex-col gap-0.5">
        <dt className="text-xs text-muted-foreground">{t('sale_before')}</dt>
        <dd className="font-medium tabular-nums">{money(plan.sale_value_before, currency)}</dd>
      </div>
    </dl>
    {unpriced.length > 0 && <p className="flex items-start gap-2 text-xs text-muted-foreground">
      <Info size={14} aria-hidden className="mt-0.5 shrink-0" />
      {t('unpriced', { formats: unpriced.join(', '), count: unpriced.length })}
    </p>}
  </section>;
}
