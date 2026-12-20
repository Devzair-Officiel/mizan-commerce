import { z } from 'zod';
import { readLabelFormat } from '@/components/stock/entry/invoiceLabelFormat';
import { AMOUNT, QUANTITY, toDecimal } from '@/components/stock/stockSchema';
import type { ConversionInput } from '@/lib/hooks/useCommonStockConversion';
import type { ProductDetail, ProductUnit, ProductVariant } from '@/lib/hooks/useProducts';
import { initialPoolUnit } from './conversionUnit';

/** Unités d'un stock commun converti : les 4 unités de contenu usuelles, et la pièce (boîte de 6, de 12). */
export const POOL_UNITS = ['kg', 'g', 'L', 'mL', 'piece'] as const satisfies readonly ProductUnit[];
export type PoolUnit = (typeof POOL_UNITS)[number];

const FAMILY: Record<ProductUnit, string> = { g: 'mass', kg: 'mass', mL: 'volume', L: 'volume', piece: 'count', m: 'length' };

/** Unités de contenu proposées pour un stock commun en `unit` : celles de sa famille (kg et g, L et mL, pièce seule). */
export const familyUnits = (unit: PoolUnit): PoolUnit[] => POOL_UNITS.filter((u) => FAMILY[u] === FAMILY[unit]);

/** Format vendu au poids, au volume ou à la longueur (vrac) : son contenu est imposé, c'est sa quantité de vente. */
export const isMeasured = (variant: ProductVariant): boolean => variant.unit !== 'piece';

/**
 * Le format passe dans un stock commun en `unit` : vendu à la pièce (son contenu se saisit, en
 * pièces pour un stock en pièces), ou dans la même famille d'unités. Un format vendu au poids, au
 * volume ou à la longueur ne passe donc jamais dans un stock en pièces.
 */
export const isConvertible = (variant: ProductVariant, unit: PoolUnit): boolean =>
  !isMeasured(variant) || FAMILY[variant.unit] === FAMILY[unit];

const validContent = (value: string): boolean => QUANTITY.test(value.trim()) && Number(toDecimal(value)) > 0;

type Translate = (key: 'content_invalid' | 'choose_format' | 'selling_required' | 'amount_invalid') => string;

/**
 * Saisie de l'étape 1. Contenu obligatoire pour un format coché vendu à la pièce, jamais prérempli ;
 * prix d'achat `null` tant qu'il suit le prix proposé par l'aperçu ; prix de vente estimé
 * jamais prérempli. La case d'écart se contrôle à l'étape 2, qui seule connaît l'écart.
 */
export function conversionSchema(t: Translate, product: ProductDetail) {
  const measured = new Set(product.variants.filter(isMeasured).map((v) => v.id));
  return z.object({
    unit: z.enum(POOL_UNITS),
    formats: z.array(z.object({
      variant_id: z.string(),
      checked: z.boolean(),
      content: z.string(),
      content_unit: z.enum(POOL_UNITS),
    }).superRefine((row, ctx) => {
      if (row.checked && !measured.has(row.variant_id) && !validContent(row.content)) {
        ctx.addIssue({ code: 'custom', path: ['content'], message: t('content_invalid') });
      }
    })).refine((rows) => rows.some((row) => row.checked), t('choose_format')),
    purchase_price: z.string().nullable()
      .refine((v) => v === null || v.trim() === '' || AMOUNT.test(v.trim()), t('amount_invalid')),
    selling_price: z.string().trim()
      .refine((v) => AMOUNT.test(v) && Number(toDecimal(v)) > 0, t('selling_required')),
    gap_acknowledged: z.boolean(),
  });
}

export type ConversionValues = z.infer<ReturnType<typeof conversionSchema>>;

export function defaultValues(product: ProductDetail, formats: ProductVariant[]): ConversionValues {
  const unit: PoolUnit = initialPoolUnit(formats, readLabelFormat);
  return {
    unit,
    formats: formats.map((v) => ({
      variant_id: v.id,
      checked: v.is_active && isConvertible(v, unit),
      content: '',
      content_unit: unit,
    })),
    purchase_price: null,
    selling_price: '',
    gap_acknowledged: false,
  };
}

/**
 * Saisie envoyée à l'aperçu ; `null` tant qu'aucun format n'est coché ou qu'un contenu manque. Un
 * format vendu au poids ou au volume envoie son propre contenu.
 */
export function conversionInput(values: Pick<ConversionValues, 'unit' | 'formats'>, formats: ProductVariant[]): ConversionInput | null {
  const byId = new Map(formats.map((v) => [v.id, v]));
  const rows = values.formats.filter((row) => row.checked);
  if (rows.length === 0) return null;
  const chosen: ConversionInput['formats'] = [];
  for (const row of rows) {
    const variant = byId.get(row.variant_id);
    if (!variant || !isConvertible(variant, values.unit)) return null;
    if (isMeasured(variant)) chosen.push({ variant_id: variant.id, unit: variant.unit, base_quantity: variant.base_quantity });
    else if (validContent(row.content)) chosen.push({ variant_id: variant.id, unit: row.content_unit, base_quantity: toDecimal(row.content) });
    else return null;
  }
  return { unit: values.unit, formats: chosen };
}
