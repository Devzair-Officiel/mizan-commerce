'use client';

import { useId, useState } from 'react';
import { useWatch } from 'react-hook-form';
import { useTranslations } from 'next-intl';
import { BottomSheet } from '@/components/ui/BottomSheet';
import { Button } from '@/components/ui/button';
import { useConversionPreview } from '@/lib/hooks/useCommonStockConversion';
import type { ProductDetail } from '@/lib/hooks/useProducts';
import { ConversionConfirmStep } from './ConversionConfirmStep';
import { ConversionFormatsStep } from './ConversionFormatsStep';
import { conversionValues, type ConversionSnapshot } from './conversionValues';
import { useConversionForm } from './useConversionForm';
import { useConversionSubmit } from './useConversionSubmit';

interface ConvertToCommonStockSheetProps {
  product: ProductDetail;
  currency: string;
  onClose: () => void;
}

/**
 * Passage d'un article existant au stock commun, en deux étapes : choisir les formats (contenus,
 * unité, aperçu du serveur, prix), puis confirmer les valeurs avant et après. Définitif. L'article est
 * figé à l'ouverture ; l'étape 2 confirme l'aperçu figé au passage, jamais un aperçu relu entre-temps.
 */
export function ConvertToCommonStockSheet({ product: current, currency, onClose }: ConvertToCommonStockSheetProps) {
  const t = useTranslations('articles.convert');
  const formId = useId();
  const [product] = useState(current);
  const conversion = useConversionForm(product);
  const preview = useConversionPreview(product.id, conversion.input);
  const [snapshot, setSnapshot] = useState<ConversionSnapshot | null>(null);
  const [stale, setStale] = useState(false);
  const submit = useConversionSubmit(product.id, conversion, () => {
    setSnapshot(null); setStale(true); void preview.refetch();
  }, onClose);
  // Aperçu affiché : le précédent reste lisible pendant un recalcul, mais « Continuer » attend le bon.
  const plan = conversion.input && !preview.isError ? preview.data ?? null : null;
  const ready = !!plan && !preview.settling && plan.open_orders.count === 0;
  const acknowledged = useWatch({ control: conversion.form.control, name: 'gap_acknowledged' });
  const awaitingAck = !!snapshot && conversionValues(snapshot).gap && !acknowledged;

  const next = conversion.form.handleSubmit((values) => {
    if (!plan || !ready || !conversion.input) return;
    const purchase = values.purchase_price ?? plan.proposed_purchase_price ?? '';
    conversion.form.setValue('gap_acknowledged', false);
    conversion.form.clearErrors('gap_acknowledged');
    setStale(false);
    setSnapshot({ input: conversion.input, plan, purchase, selling: values.selling_price });
  });
  const back = () => { setSnapshot(null); submit.reset(); if (submit.blocked) void preview.refetch(); };
  const close = () => { if (!submit.pending) onClose(); };

  const footer = <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
    <Button type="button" variant="outline" className="h-11 rounded-full" disabled={submit.pending} onClick={snapshot ? back : close}>
      {t(snapshot ? 'back' : 'cancel')}
    </Button>
    {snapshot
      ? <Button type="button" className="h-11 rounded-full" disabled={submit.pending || !!submit.blocked || awaitingAck} onClick={() => submit.confirm(snapshot)}>
        {t(submit.pending ? 'confirming' : 'confirm')}
      </Button>
      : <Button type="submit" form={formId} className="h-11 rounded-full" disabled={!ready}>{t('continue')}</Button>}
  </div>;
  return <BottomSheet open onClose={close} title={t('title')} footer={footer}
    description={t(snapshot ? 'step_confirm' : 'step_formats', { name: product.name })}>
    {snapshot
      ? <ConversionConfirmStep snapshot={snapshot} currency={currency} form={conversion.form} blocked={submit.blocked} error={submit.error} />
      : <form id={formId} noValidate onSubmit={next}>
        <ConversionFormatsStep conversion={conversion} preview={preview} plan={plan} stale={stale} currency={currency} />
      </form>}
  </BottomSheet>;
}
