'use client';

import { Controller } from 'react-hook-form';
import { useTranslations } from 'next-intl';
import { AlertTriangle, Info, Loader2 } from 'lucide-react';
import { FormField } from '@/components/form/FormField';
import { FormSelect } from '@/components/form/FormSelect';
import type { ConversionPlan, useConversionPreview } from '@/lib/hooks/useCommonStockConversion';
import { useServerMessage } from '@/lib/hooks/useServerMessage';
import { POOL_UNITS } from './conversionForm';
import { rejection } from './conversionErrors';
import { ConversionFormatRow } from './ConversionFormatRow';
import { ConversionOpenOrders } from './ConversionOpenOrders';
import { ConversionPriceFields } from './ConversionPriceFields';
import { ConversionPreviewSummary } from './ConversionPreviewSummary';
import type { ConversionForm } from './useConversionForm';

interface ConversionFormatsStepProps {
  conversion: ConversionForm;
  preview: ReturnType<typeof useConversionPreview>;
  /** Aperçu affiché (le précédent pendant un recalcul) ; `null` sans saisie complète ou en erreur. */
  plan: ConversionPlan | null;
  /** Le stock a changé depuis l'aperçu confirmé : les chiffres ont été relus. */
  stale: boolean;
  currency: string;
}

/** Étape 1 : unité du stock commun, formats et contenus, aperçu du serveur, commandes ouvertes et prix. */
export function ConversionFormatsStep({ conversion, preview, plan, stale, currency }: ConversionFormatsStepProps) {
  const t = useTranslations('articles.convert');
  const tf = useTranslations('articles.form');
  const serverMessage = useServerMessage();
  const { form, formats, unit, input, changeUnit } = conversion;
  const refused = rejection(preview.error, input);
  const lines = new Map(plan?.lines.map((line) => [line.variant_id, line]));
  const chooseError = form.formState.errors.formats?.root?.message ?? form.formState.errors.formats?.message;

  return <div className="flex flex-col gap-5">
    {stale && <p role="status" className="flex items-start gap-2 rounded-2xl border border-amber-500/30 bg-amber-500/5 px-4 py-3 text-sm">
      <AlertTriangle size={18} aria-hidden className="mt-0.5 shrink-0 text-amber-700 dark:text-amber-400" />{t('stale')}
    </p>}
    <p className="text-sm text-muted-foreground">{t('intro')}</p>
    <div className="flex flex-col gap-2">
      <FormField label={t('unit')} required help={t('unit_help', { unit })}>
        {(c) => <Controller control={form.control} name="unit" render={({ field }) => (
          <FormSelect control={c} value={field.value} onChange={changeUnit} triggerRef={field.ref}
            options={POOL_UNITS.map((u) => ({ value: u, label: tf('unit_short', { unit: u }) }))} />
        )} />}
      </FormField>
      {unit === 'piece' && <p className="flex items-start gap-2 text-xs text-muted-foreground">
        <Info size={14} aria-hidden className="mt-0.5 shrink-0" />{t('piece_when')}
      </p>}
    </div>
    <fieldset className="flex min-w-0 flex-col gap-2">
      <legend className="mb-2 text-[0.8125rem] font-medium text-foreground">{t('formats')}</legend>
      <ul className="flex flex-col gap-2">
        {formats.map((variant, index) => (
          <ConversionFormatRow key={variant.id} form={form} index={index} variant={variant} unit={unit}
            line={lines.get(variant.id)} error={refused.byVariant[variant.id]} currency={currency} />
        ))}
      </ul>
      {chooseError && <p className="text-xs font-medium text-red-700 dark:text-red-400">{chooseError}</p>}
    </fieldset>
    {refused.general.map((message) => <p key={message} role="alert" className="text-sm font-medium text-red-700 dark:text-red-400">{serverMessage(message)}</p>)}
    {!input && <p className="text-sm text-muted-foreground">{t('preview_waiting')}</p>}
    {input && !plan && preview.settling && <p className="flex items-center gap-2 text-sm text-muted-foreground">
      <Loader2 size={16} aria-hidden className="animate-spin" />{t('preview_loading')}
    </p>}
    {plan && <ConversionPreviewSummary plan={plan} currency={currency} />}
    {plan && plan.open_orders.count > 0 && <ConversionOpenOrders orders={plan.open_orders} />}
    <ConversionPriceFields form={form} unit={unit} proposed={plan?.proposed_purchase_price ?? null} currency={currency} />
  </div>;
}
