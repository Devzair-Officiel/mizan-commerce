import { ApiError } from '@/lib/api-client';
import type { ConversionInput, ConversionOpenOrders } from '@/lib/hooks/useCommonStockConversion';

const isRecord = (value: unknown): value is Record<string, unknown> => typeof value === 'object' && value !== null;

/** Textes d'une erreur de validation, dans l'ordre (listes et objets imbriqués). */
function messagesOf(value: unknown): string[] {
  if (typeof value === 'string') return [value];
  if (Array.isArray(value)) return value.flatMap(messagesOf);
  return isRecord(value) ? Object.values(value).flatMap(messagesOf) : [];
}

/**
 * Refus de l'API (400) : messages de l'article (`product`, `unit`, `formats` en liste) d'un côté,
 * message de chaque format (`formats: [{}, {base_quantity: [...]}]`, dans l'ordre de la saisie) de
 * l'autre. Une 400 sans `errors` (règle de stock) donne son `detail`.
 */
export function rejection(error: unknown, input: ConversionInput | null) {
  const general: string[] = [];
  const byVariant: Record<string, string> = {};
  if (!(error instanceof ApiError) || error.status !== 400 || !isRecord(error.data)) return { general, byVariant };
  const { errors, detail } = error.data;
  if (!isRecord(errors)) return { general: typeof detail === 'string' ? [detail] : [], byVariant };
  for (const [field, value] of Object.entries(errors)) {
    if (field === 'formats' && Array.isArray(value) && value.some(isRecord)) {
      value.forEach((row, index) => {
        const [message] = messagesOf(row);
        const variantId = input?.formats[index]?.variant_id;
        if (message && variantId) byVariant[variantId] = message;
      });
    } else if (field !== 'gap_acknowledged') {
      general.push(...messagesOf(value));
    }
  }
  return { general, byVariant };
}

/** 400 sur la case d'écart : le serveur voit un écart que l'étape 2 n'a pas fait reconnaître. */
export const gapRefused = (error: unknown): boolean =>
  error instanceof ApiError && error.status === 400 && isRecord(error.data) && isRecord(error.data.errors)
  && 'gap_acknowledged' in error.data.errors;

/** Code d'un refus 409 : `stale` (stock changé depuis l'aperçu) ou `open_orders`. */
export function conflictOf(error: unknown): { code: 'stale' } | { code: 'open_orders'; orders: ConversionOpenOrders } | null {
  if (!(error instanceof ApiError) || error.status !== 409 || !isRecord(error.data)) return null;
  const { code, order_numbers: numbers, count } = error.data;
  if (code === 'stale') return { code };
  if (code === 'open_orders' && Array.isArray(numbers) && typeof count === 'number') {
    return { code, orders: { numbers: numbers.filter((n): n is string => typeof n === 'string'), count } };
  }
  return null;
}
