/** Quantité en millièmes entiers : les quantités ont au plus 3 décimales, le calcul reste exact. */
const thousandths = (value: number) => Math.round(value * 1000);

/**
 * Nombre de formats entiers que contient le stock commun (« environ 14 »), calculé comme
 * `available_quantity` de l'API (Decimal) : en millièmes entiers, 0,3 / 0,1 donne 3, jamais 2.
 * Rien sans stock positif ni contenu positif.
 */
export function formatsInStock(stock: number | null, content: number | null): number | null {
  if (stock === null || content === null) return null;
  const [have, each] = [thousandths(stock), thousandths(content)];
  return have > 0 && each > 0 ? Math.floor(have / each) : null;
}
