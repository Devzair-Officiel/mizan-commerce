import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { IntlMessageFormat } from 'intl-messageformat';
import { lineTotalCents, quantitiesByUnit, scaledInteger } from './stockSums.ts';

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
