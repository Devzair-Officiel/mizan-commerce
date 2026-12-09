import { test } from 'node:test';
import assert from 'node:assert/strict';
import { amount, commonMargin, margin } from './margin.ts';

const rate = (result) => Math.round(result.rate);

test('marge d’un format à son propre stock', () => {
  assert.deepEqual(margin(20, 12), { rate: 40, amount: 8 });
  assert.equal(margin(20, null), null);
  assert.equal(margin(null, 12), null);
});

test('stock commun : seaux de 4, 7 et 23 kg à 6,50 € / kg', () => {
  const perKg = amount('6,50');
  assert.equal(rate(commonMargin(50, perKg, 4)), 48);
  assert.equal(rate(commonMargin(80, perKg, 7)), 43);
  assert.equal(rate(commonMargin(230, perKg, 23)), 35);
  assert.equal(commonMargin(50, perKg, 4).amount, 24);
});

test('stock commun : rien tant qu’il manque le prix d’achat, le contenu ou le prix de vente', () => {
  assert.equal(commonMargin(50, null, 4), null);
  assert.equal(commonMargin(50, 6.5, null), null);
  assert.equal(commonMargin(50, 6.5, 0), null);
  assert.equal(commonMargin(null, 6.5, 4), null);
});
