import { scaledInteger, stockValueCents } from '@/components/stock/stockSums';
import type { ConversionInput, ConversionPlan } from '@/lib/hooks/useCommonStockConversion';

/** Ce que l'étape 2 confirme : l'aperçu lu et les prix saisis, figés au passage à l'étape 2. */
export interface ConversionSnapshot {
  input: ConversionInput;
  plan: ConversionPlan;
  /** Prix d'achat par unité, vide sans prix d'achat. */
  purchase: string;
  selling: string;
}

export interface ValueChange {
  before: bigint;
  after: bigint;
}

/**
 * Valeurs d'achat et de vente avant et après, en centimes : après = quantité comptée × prix, arrondie
 * une fois au demi-centime supérieur, comme le serveur. `gap` : l'une des deux change.
 */
export function conversionValues({ plan, purchase, selling }: ConversionSnapshot) {
  const change = (before: string, price: string): ValueChange => ({
    before: scaledInteger(before, 2) ?? BigInt(0),
    after: stockValueCents(plan.counted_quantity, price) ?? BigInt(0),
  });
  const values = { purchase: change(plan.purchase_value_before, purchase), sale: change(plan.sale_value_before, selling) };
  return { ...values, gap: values.purchase.before !== values.purchase.after || values.sale.before !== values.sale.after };
}

export type ConversionValueSummary = ReturnType<typeof conversionValues>;
