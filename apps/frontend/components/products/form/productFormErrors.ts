import type { FieldErrors } from 'react-hook-form';
import { ApiError } from '@/lib/api-client';
import { POOL_FIELDS, ROW_FIELDS, type FormatRow, type PoolField, type ProductFormValues, type RowField } from './productFormSchema';

/** Champ du formulaire qui peut porter une erreur, dans l'ordre d'affichage. */
export type ProductFieldPath = 'name' | 'unit' | 'description' | `formats.${number}.${RowField}` | `pool.${PoolField}`;

/** Clé du message affiché pour une erreur renvoyée par le serveur (`articles.form`). */
type FormMessage = 'name_taken' | 'format_name_taken' | 'sku_taken' | 'field_invalid';

/** Message d'une erreur du serveur : clé fixe du formulaire, ou texte de l'API à traduire (`useServerMessage`). */
export type ServerMessage = { key: FormMessage } | { text: string };

/** Premier champ en erreur après la validation du schéma : informations, formats ligne par ligne, puis stock commun. */
export function firstError(errors: FieldErrors<ProductFormValues>): ProductFieldPath | undefined {
  if (errors.name) return 'name';
  if (errors.unit) return 'unit';
  if (errors.description) return 'description';
  const rows: (FieldErrors<FormatRow> | undefined)[] = Array.isArray(errors.formats) ? errors.formats : [];
  for (const [i, row] of rows.entries()) {
    const field = row && ROW_FIELDS.find((f) => row[f]);
    if (field) return `formats.${i}.${field}`;
  }
  const pool = POOL_FIELDS.find((f) => errors.pool?.[f]);
  return pool && `pool.${pool}`;
}

const isRecord = (value: unknown): value is Record<string, unknown> => Boolean(value) && typeof value === 'object' && !Array.isArray(value);
const texts = (value: unknown): string[] => (Array.isArray(value) ? value.filter((v): v is string => typeof v === 'string') : []);

/** Champ de l'API → champ de la ligne. Le rattachement au stock commun et l'unité s'affichent sur le nom et le contenu. */
const ROW_FIELD_OF: Record<string, RowField> = {
  packaging_name: 'name', id: 'name', uses_common_stock: 'name', unit: 'content', base_quantity: 'content',
  selling_price: 'selling_price', purchase_price: 'purchase_price', initial_stock: 'initial_stock',
  low_stock_threshold: 'low_stock_threshold', sku: 'sku', barcode: 'barcode',
};

/** Message d'un champ de ligne : clés fixes pour les doublons et les montants, texte de l'API pour le stock commun. */
function rowMessage(apiField: string, text: string): ServerMessage {
  if (apiField === 'packaging_name') return { key: 'format_name_taken' };
  if (apiField === 'sku') return { key: 'sku_taken' };
  return text && ['id', 'uses_common_stock', 'unit', 'base_quantity'].includes(apiField) ? { text } : { key: 'field_invalid' };
}

type Found = { path: ProductFieldPath; message: ServerMessage };

function rowErrors(rows: Record<string, unknown>): Found[] {
  const found: Found[] = [];
  const sorted = Object.entries(rows).sort(([a], [b]) => Number(a) - Number(b));
  for (const [i, row] of sorted) {
    if (!isRecord(row)) continue;
    const byField = new Map<RowField, ServerMessage>();
    for (const [apiField, value] of Object.entries(row)) {
      const field = ROW_FIELD_OF[apiField];
      const [text = ''] = texts(value);
      if (field && !byField.has(field)) byField.set(field, rowMessage(apiField, text));
    }
    for (const field of ROW_FIELDS) {
      const message = byField.get(field);
      if (message) found.push({ path: `formats.${Number(i)}.${field}`, message });
    }
  }
  return found;
}

/**
 * Erreurs renvoyées par l'API (`{detail, errors: {name, variants, stock_pool}}`), dans l'ordre
 * d'affichage : `fields` sur un champ du formulaire, `global` sans champ (dernier format en vente,
 * stock commun sans format qui y puise…), à afficher tels quels après traduction.
 */
export function serverErrors(err: unknown): { fields: Found[]; global: string[] } {
  const empty = { fields: [], global: [] };
  if (!(err instanceof ApiError) || err.status !== 400) return empty;
  const errors = (err.data as { errors?: unknown } | null)?.errors;
  if (!isRecord(errors)) return empty;
  const fields: Found[] = [];
  const global: string[] = [];
  if ('name' in errors) fields.push({ path: 'name', message: { key: 'name_taken' } });
  if ('description' in errors) fields.push({ path: 'description', message: { key: 'field_invalid' } });
  if (isRecord(errors.variants)) fields.push(...rowErrors(errors.variants));
  else global.push(...texts(errors.variants));
  const pool = errors.stock_pool;
  if (isRecord(pool)) {
    for (const [apiField, value] of Object.entries(pool)) {
      const field = POOL_FIELDS.find((f) => f === apiField);
      const [text] = texts(value);
      if (field) fields.push({ path: `pool.${field}`, message: text ? { text } : { key: 'field_invalid' } });
      else global.push(...texts(value));
    }
  } else {
    global.push(...texts(pool));
  }
  fields.sort((a, b) => Number(a.path.startsWith('pool.')) - Number(b.path.startsWith('pool.')));
  return { fields, global };
}
