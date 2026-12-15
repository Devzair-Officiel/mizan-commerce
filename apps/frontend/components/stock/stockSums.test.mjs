import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { IntlMessageFormat } from 'intl-messageformat';
import { centsToDecimal, lineTotal, lineTotalCents, quantitiesByUnit, scaledInteger, stockValueCents } from './stockSums.ts';

test('décimal saisi en entier exact, virgule ou point', () => {
  assert.equal(scaledInteger('1,005', 3), BigInt(1005));
  assert.equal(scaledInteger(' 2.5 ', 3), BigInt(2500));
  assert.equal(scaledInteger('12', 2), BigInt(1200));
  assert.equal(scaledInteger('1,0055', 3), null);
  assert.equal(scaledInteger('', 2), null);
  assert.equal(scaledInteger('abc', 2), null);
  assert.equal(scaledInteger('-1', 2), null);
});

test('total de ligne au demi-centime supérieur, sans flottant', () => {
  // En flottant, Math.round(1.005 * 1 * 100) donne 100 (1.005 vaut 1.00499…).
  assert.equal(lineTotalCents('1,005', '1,00'), 101);
  assert.equal(lineTotalCents('47.765', '17.00'), 81201);
  assert.equal(lineTotalCents('2', '40'), 8000);
  assert.equal(lineTotalCents('0,1', '0,1'), 1);
  assert.equal(lineTotalCents('0,004', '1'), 0);
  // Grande ligne : produit au-delà des entiers sûrs d'un flottant (1,2 × 10¹⁶), exact quand même.
  assert.equal(lineTotalCents('12345678,901', '9876,54'), 12193259149288);
});

test('total en centimes exacts, au-delà des entiers sûrs', () => {
  assert.equal(lineTotal('1,005', '1,00'), BigInt(101));
  // Decimal de Python, quantize(ROUND_HALF_UP) : 1234567890122215432109,88.
  assert.equal(lineTotal('123456789012,345', '9999999999,99'), BigInt('123456789012221543210988'));
  assert.equal(lineTotal('x', '1'), null);
});

test('valeur d’un stock à un prix par unité, comme value_after de l’API', () => {
  // Cas de référence de la spec (§ 4) : 87,250 kg à 11,50 €/kg et 8,00 €/kg.
  assert.equal(stockValueCents('87.250', '11.50'), BigInt(100338));
  assert.equal(stockValueCents('87.250', '8.00'), BigInt(69800));
  // Seaux de 4, 7 et 23 kg (§ 7) : 15 kg à 14,80 €/kg, demi-centime arrondi vers le haut.
  assert.equal(stockValueCents('15.000', '14.80'), BigInt(22200));
  assert.equal(stockValueCents('0.125', '0.10'), BigInt(1));
  // Sans prix d'achat : 0 ; stock illisible : rien.
  assert.equal(stockValueCents('15.000', ''), BigInt(0));
  assert.equal(stockValueCents('', ''), null);
  assert.equal(stockValueCents('15', '1,234'), null);
});

test('centimes au format décimal de l’API', () => {
  assert.equal(centsToDecimal(BigInt(130338)), '1303.38');
  assert.equal(centsToDecimal(BigInt(5)), '0.05');
  assert.equal(centsToDecimal(BigInt(0)), '0.00');
  assert.equal(centsToDecimal(BigInt(-5)), '-0.05');
  assert.equal(centsToDecimal(BigInt(-12345)), '-123.45');
  assert.equal(centsToDecimal(BigInt('123456789012344876543210')), '1234567890123448765432.10');
});

test('total de ligne absent sans quantité ou prix lisible', () => {
  assert.equal(lineTotalCents('', '5'), null);
  assert.equal(lineTotalCents('2', ''), null);
  assert.equal(lineTotalCents('2', '1,234'), null);
});

test('quantités par type de ligne : pièces d’un stock commun à part des formats comptés', () => {
  const lines = [
    { quantity: '12', unit: 'piece', pool: false },
    { quantity: '300', unit: 'piece', pool: true },
    { quantity: '2,5', unit: 'kg', pool: true },
    { quantity: '0,1', unit: 'kg', pool: true },
    { quantity: '', unit: 'piece', pool: false },
  ];
  assert.deepEqual(quantitiesByUnit(lines), {
    units: 12,
    pools: [{ unit: 'piece', quantity: 300 }, { unit: 'kg', quantity: 2.6 }],
  });
  assert.deepEqual(quantitiesByUnit([{ quantity: '26', unit: 'piece', pool: false }]), { units: 26, pools: [] });
});

/** Libellé `stock.common.quantity_pool_pieces` dans une langue. */
function poolPieces(locale, count) {
  const messages = JSON.parse(readFileSync(new URL(`../../messages/${locale}.json`, import.meta.url), 'utf8'));
  return new IntlMessageFormat(messages.stock.common.quantity_pool_pieces, locale).format({ count, label: String(count) });
}

test('pièces d’un stock commun nommées dans les trois langues', () => {
  assert.equal(poolPieces('fr', 300), '300 pièces (stock commun)');
  assert.equal(poolPieces('fr', 1), '1 pièce (stock commun)');
  assert.equal(poolPieces('en', 300), '300 pieces (shared stock)');
  assert.equal(poolPieces('ar', 300), '300 قطع (المخزون المشترك)');
});
