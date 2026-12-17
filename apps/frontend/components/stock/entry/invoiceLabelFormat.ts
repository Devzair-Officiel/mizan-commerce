import type { ProductUnit } from '@/lib/hooks/useProducts';

/**
 * Unité de vente d'un symbole lu, et rang du décalage de la virgule pour s'y ramener : 75 cl → 0,75 L,
 * 500 mg → 0,5 g. cm et mm ne sont pas proposés.
 */
const UNITS: Record<string, [ProductUnit, number]> = {
  mg: ['g', 3], g: ['g', 0], kg: ['kg', 0], ml: ['mL', 0], cl: ['L', 2], dl: ['L', 1], l: ['L', 0], m: ['m', 0],
};
/**
 * Quantité d'un format (« 5kg », « 100 ml », « 1,5 kg ») : nombre puis unité, ni collés à une lettre
 * ou à un chiffre (« 5 lots », « REF4412 »), sauf un nombre de colis qui suit (« 500gx24 »).
 */
const QUANTITY = /(?<![\p{L}\d.,])(\d+(?:[.,]\d+)?)\s*(mg|kg|g|ml|cl|dl|l|cm|mm|m)(?=$|[^\p{L}\d]|[x×]\d)/giu;
/** Nombre de pièces devant la quantité (« 2 x 500 g », « 6×1L ») : le format en contient plusieurs. */
const MULTIPLIED = /\d\s*[x×*]\s*$/i;
/** Contenu accepté par le formulaire : 11 chiffres avant la virgule, 3 après au plus. */
const CONTENT = /^\d{1,11}(?:\.\d{1,3})?$/;

export interface LabelFormat {
  unit: ProductUnit;
  /** Contenu du format en texte décimal (« 1.5 »), jamais converti en nombre à virgule flottante. */
  content: string;
}

const PIECE: LabelFormat = { unit: 'piece', content: '1' };

/**
 * `number` (« 1.5 ») divisé par 10^`places` en déplaçant la virgule dans le texte, sans calcul :
 * (« 1.5 », 2) → « 0.015 ». Zéros inutiles retirés (« 0.500 » → « 0.5 »).
 */
function shiftDecimal(number: string, places: number): string {
  const [whole = '', fraction = ''] = number.split('.');
  const digits = whole.padStart(places + 1, '0') + fraction;
  const point = digits.length - fraction.length - places;
  const integer = digits.slice(0, point).replace(/^0+(?=\d)/, '');
  const decimals = digits.slice(point).replace(/0+$/, '');
  return decimals ? `${integer}.${decimals}` : integer;
}

/**
 * Unité de vente et contenu proposés depuis le libellé lu : « Seau de miel 5kg » → kg, 5 ;
 * « Pot 500 g x24 » → g, 500 (x24 compte des colis) ; « Huile 75 cl » → L, 0.75. Une pièce de contenu 1
 * quand le libellé n'a pas de quantité, en a plusieurs (« 2 x 500 g »), est en cm ou mm, ou demanderait
 * plus de 3 décimales (« 0,5 mg » : jamais arrondi).
 */
export function readLabelFormat(label: string): LabelFormat {
  const found = [...label.matchAll(QUANTITY)];
  const match = found[0];
  if (found.length !== 1 || !match) return PIECE;
  const [, number = '', symbol = ''] = match;
  const read = UNITS[symbol.toLowerCase()];
  const multiplied = MULTIPLIED.test(label.slice(0, match.index));
  if (!read || multiplied) return PIECE;
  const [unit, places] = read;
  const content = shiftDecimal(number.replace(',', '.'), places);
  if (!CONTENT.test(content) || !/[1-9]/.test(content)) return PIECE;
  return { unit, content };
}
