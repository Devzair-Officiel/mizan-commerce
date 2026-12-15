'use client';

import { useState } from 'react';
import { useTranslations } from 'next-intl';
import { toDecimal } from '@/components/stock/stockSchema';
import {
  useConvertToCommonStock, type ConversionOpenOrders, type ConversionPayload,
} from '@/lib/hooks/useCommonStockConversion';
import { useServerMessage } from '@/lib/hooks/useServerMessage';
import { notify } from '@/lib/notify';
import { conflictOf, gapRefused, rejection } from './conversionErrors';
import { conversionValues, type ConversionSnapshot } from './conversionValues';
import type { ConversionForm } from './useConversionForm';

/** Confirmation : stock de chaque format vu à l'aperçu, valeurs « avant », prix et écart reconnu. */
function payloadOf({ input, plan, purchase, selling }: ConversionSnapshot, acknowledged: boolean): ConversionPayload {
  const stocks = new Map(plan.lines.map((line) => [line.variant_id, line.stock_quantity]));
  return {
    unit: input.unit,
    formats: input.formats.map((f) => ({ ...f, expected_stock: stocks.get(f.variant_id) ?? '0' })),
    purchase_price: purchase.trim() ? toDecimal(purchase) : null,
    selling_price: toDecimal(selling),
    purchase_value_before: plan.purchase_value_before,
    sale_value_before: plan.sale_value_before,
    gap_acknowledged: acknowledged,
  };
}

/**
 * Passage au stock commun depuis l'étape 2. Stock changé depuis l'aperçu (409 `stale`) : `onStale`
 * ramène à l'étape 1 et relit l'aperçu ; commandes ouvertes (409) : `blocked` les liste ; autre
 * refus (400) : `error`, traduit s'il est répertorié.
 */
export function useConversionSubmit(productId: string, { form }: ConversionForm, onStale: () => void, onClose: () => void) {
  const t = useTranslations('articles.convert');
  const tc = useTranslations('stock.common');
  const serverMessage = useServerMessage();
  const convert = useConvertToCommonStock(productId);
  const [blocked, setBlocked] = useState<ConversionOpenOrders | null>(null);
  const [error, setError] = useState<string | null>(null);

  const fail = (err: unknown) => {
    const conflict = conflictOf(err);
    if (conflict?.code === 'stale') return onStale();
    if (conflict?.code === 'open_orders') return setBlocked(conflict.orders);
    if (gapRefused(err)) return form.setError('gap_acknowledged', { message: t('gap_required') });
    const [message] = rejection(err, null).general;
    if (message) setError(serverMessage(message));
    else notify.error(tc('save_error'));
  };

  const confirm = (snapshot: ConversionSnapshot) => {
    const acknowledged = form.getValues('gap_acknowledged');
    if (conversionValues(snapshot).gap && !acknowledged) {
      form.setError('gap_acknowledged', { message: t('gap_required') });
      return;
    }
    setError(null);
    convert.mutate(payloadOf(snapshot, acknowledged), {
      onSuccess: () => { notify.success(t('done')); onClose(); },
      onError: fail,
    });
  };

  const reset = () => { setBlocked(null); setError(null); };
  return { confirm, reset, blocked, error, pending: convert.isPending || convert.isSuccess };
}
