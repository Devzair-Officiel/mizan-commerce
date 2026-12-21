'use client';

import type { UseFormReturn } from 'react-hook-form';
import { useTranslations } from 'next-intl';
import { AlertTriangle, ArrowRight } from 'lucide-react';
import { centsToDecimal, scaledInteger } from '@/components/stock/stockSums';
import { useStockFormat } from '@/components/stock/useStockFormat';
import type { ConversionOpenOrders as OpenOrders } from '@/lib/hooks/useCommonStockConversion';
import { useFormatMoney } from '@/lib/hooks/useFormat';
import type { ConversionValues } from './conversionForm';
import { ConversionOpenOrders } from './ConversionOpenOrders';
import { conversionValues, type ConversionSnapshot, type ValueChange } from './conversionValues';

interface ConversionConfirmStepProps {
  snapshot: ConversionSnapshot;
  currency: string;
  form: UseFormReturn<ConversionValues>;
  /** Commandes ouvertes apparues depuis l'aperçu (409 à la confirmation). */
  blocked: OpenOrders | null;
  error: string | null;
}

/**
 * Étape 2 : valeurs d'achat et de vente avant et après, calculées comme le serveur (au centime). Un
 * écart se reconnaît par une case obligatoire ; sans écart, pas de case. Rappel : c'est définitif.
 */
export function ConversionConfirmStep({ snapshot, currency, form, blocked, error }: ConversionConfirmStepProps) {
  const t = useTranslations('articles.convert');
  const { withUnit } = useStockFormat();
  const money = useFormatMoney();
  const { plan } = snapshot;
  const values = conversionValues(snapshot);
  const partial = scaledInteger(plan.counted_quantity, 3) !== scaledInteger(plan.quantity, 3);
  const gapError = form.formState.errors.gap_acknowledged?.message;
  const row = (label: string, change: ValueChange) => <div className="flex flex-col gap-1">
    <dt className="text-xs text-muted-foreground">{label}</dt>
    <dd className="flex flex-wrap items-center gap-2 text-sm tabular-nums">
      <span>{money(centsToDecimal(change.before), currency)}</span>
      <ArrowRight size={14} aria-label={t('after')} className="shrink-0 text-muted-foreground rtl:rotate-180" />
      <span className={change.before === change.after ? 'font-medium' : 'font-semibold text-amber-700 dark:text-amber-400'}>
        {money(centsToDecimal(change.after), currency)}
      </span>
    </dd>
  </div>;

  return <div className="flex flex-col gap-5">
    <p className="text-sm">{t('summary', { quantity: withUnit(plan.quantity, plan.unit), unit: plan.unit, formats: snapshot.input.formats.length })}</p>
    <dl className="grid gap-3 rounded-2xl bg-muted/60 px-4 py-3">
      {row(t('purchase_value'), values.purchase)}
      {row(t('sale_value'), values.sale)}
    </dl>
    {partial && <p className="text-xs text-muted-foreground">{t('counted_note', { counted: withUnit(plan.counted_quantity, plan.unit) })}</p>}
    {values.gap && <section className="flex flex-col gap-2 rounded-2xl border border-amber-500/30 bg-amber-500/5 px-4 py-3">
      <p className="flex items-start gap-2 text-sm">
        <AlertTriangle size={16} aria-hidden className="mt-0.5 shrink-0 text-amber-700 dark:text-amber-400" />{t('gap')}
      </p>
      <label className="flex min-h-11 cursor-pointer items-center gap-3 text-sm font-medium">
        <input type="checkbox" {...form.register('gap_acknowledged')} aria-invalid={gapError ? true : undefined}
          aria-describedby={gapError ? 'conversion-gap-error' : undefined} className="size-5 shrink-0 accent-primary" />
        {t('gap_ack')}
      </label>
      {gapError && <p id="conversion-gap-error" className="text-xs font-medium text-red-700 dark:text-red-400">{gapError}</p>}
    </section>}
    <p className="text-sm font-medium">{t('definitive')}</p>
    {blocked && <ConversionOpenOrders orders={blocked} />}
    {error && <p role="alert" className="text-sm font-medium text-red-700 dark:text-red-400">{error}</p>}
  </div>;
}
