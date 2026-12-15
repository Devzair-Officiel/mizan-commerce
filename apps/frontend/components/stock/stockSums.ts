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
 * Total d'une ligne en centimes : millièmes de quantité × centimes de prix, arrondi au demi
 * supérieur comme l'API, sans flottant (1,005 × 1,00 → 101) ; `null` sans quantité ou prix lisible.
 */
export function lineTotalCents(quantity: string, price: string): number | null {
  const q = scaledInteger(quantity, 3);
  const p = scaledInteger(price, 2);
  return q === null || p === null ? null : Number((q * p + BigInt(500)) / BigInt(1000));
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
