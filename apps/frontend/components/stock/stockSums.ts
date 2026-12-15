import type { ProductUnit } from '@/lib/hooks/useProducts';

const DECIMAL = /^(\d+)(?:[.,](\d*))?$/;
const ZERO = BigInt(0);

/** « 1,005 » en entier de `digits` décimales (1005n) ; `null` si illisible ou trop précis. */
export function scaledInteger(value: string, digits: number): bigint | null {
  const match = DECIMAL.exec(value.trim());
  const fraction = match?.[2] ?? '';
  if (!match || fraction.length > digits) return null;
  return BigInt(match[1] + fraction.padEnd(digits, '0'));
}

/**
 * Quantité × prix en centimes exacts : millièmes de quantité × centimes de prix, arrondi une fois au
 * demi supérieur comme l'API, sans flottant (1,005 × 1,00 → 101n) ; `null` sans quantité ou prix lisible.
 */
export function lineTotal(quantity: string, price: string): bigint | null {
  const q = scaledInteger(quantity, 3);
  const p = scaledInteger(price, 2);
  return q === null || p === null ? null : (q * p + BigInt(500)) / BigInt(1000);
}

/** Total d'une ligne en centimes (`lineTotal`), en nombre pour l'affichage d'une saisie. */
export function lineTotalCents(quantity: string, price: string): number | null {
  const total = lineTotal(quantity, price);
  return total === null ? null : Number(total);
}

/**
 * Valeur d'un stock à un prix par unité, en centimes, comme `ConversionPlan.value_after` de l'API :
 * prix vide (aucun prix d'achat), 0 ; `null` si la quantité ou le prix est illisible.
 */
export function stockValueCents(quantity: string, price: string): bigint | null {
  return price.trim() === '' ? (scaledInteger(quantity, 3) === null ? null : ZERO) : lineTotal(quantity, price);
}

/** Centimes au format décimal de l'API (12345n → « 123.45 », -5n → « -0.05 »), sans flottant. */
export function centsToDecimal(cents: bigint): string {
  const abs = cents < ZERO ? -cents : cents;
  const hundred = BigInt(100);
  return `${cents < ZERO ? '-' : ''}${abs / hundred}.${String(abs % hundred).padStart(2, '0')}`;
}

/** Quantités d'une saisie : formats comptés d'un côté, chaque unité de stock commun de l'autre. */
export interface QuantitiesByUnit {
  units: number;
  pools: { unit: ProductUnit; quantity: number }[];
}

/**
 * Somme des quantités lisibles par type de ligne : jamais de kg avec des pièces, ni de pièces
 * d'un stock commun (gélules) avec des formats comptés (pots).
 */
export function quantitiesByUnit(lines: readonly { quantity: string; unit: ProductUnit; pool: boolean }[]): QuantitiesByUnit {
  let units = ZERO;
  const pools = new Map<ProductUnit, bigint>();
  for (const line of lines) {
    const quantity = scaledInteger(line.quantity, 3) ?? ZERO;
    if (line.pool) pools.set(line.unit, (pools.get(line.unit) ?? ZERO) + quantity);
    else units += quantity;
  }
  const value = (thousandths: bigint) => Number(thousandths) / 1000;
  return { units: value(units), pools: [...pools].map(([unit, quantity]) => ({ unit, quantity: value(quantity) })) };
}
