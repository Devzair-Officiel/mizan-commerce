import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { IntlMessageFormat } from 'intl-messageformat';
import { stockQuantityValues } from './stockQuantity.ts';

/** Chiffres latins en arabe, comme `lib/format.ts`. */
const BCP47 = { fr: 'fr', en: 'en', ar: 'ar-u-nu-latn' };

/** Texte de `stock.common.stock_quantity` dans une langue, comme l'affiche le tableau de bord. */
function stockText(locale, qty, unit, options) {
  const messages = JSON.parse(readFileSync(new URL(`../messages/${locale}.json`, import.meta.url), 'utf8'));
  const number = new Intl.NumberFormat(BCP47[locale], { maximumFractionDigits: 3 });
  const values = stockQuantityValues(qty, unit, (n) => number.format(n), options);
  return new IntlMessageFormat(messages.stock.common.stock_quantity, locale).format(values);
}

test('pièces : accord sur la quantité, négatifs compris', () => {
  assert.equal(stockText('fr', '1', 'piece'), '1 pièce');
  assert.equal(stockText('fr', '13', 'piece'), '13 pièces');
  assert.equal(stockText('fr', '-3', 'piece'), '-3 pièces');
  assert.equal(stockText('en', '1', 'piece'), '1 piece');
  assert.equal(stockText('en', '0', 'piece'), '0 pieces');
  assert.equal(stockText('ar', '5', 'piece'), '5 قطع');
  assert.equal(stockText('ar', '12', 'piece'), '12 قطعة');
});

test('vrac et stock commun : quantité dans l’unité, nombre dans la langue', () => {
  assert.equal(stockText('fr', '87.250', 'kg', { baseQuantity: '1' }), '87,25 kg');
  assert.equal(stockText('en', '87.250', 'kg', { baseQuantity: '1' }), '87.25 kg');
  assert.equal(stockText('fr', '2.5', 'L'), '2,5 L');
});

test('format composé : nom du format, sinon « en stock »', () => {
  const options = { baseQuantity: '0.75', packagingName: 'Bouteille 75 cL' };
  assert.equal(stockText('fr', '50', 'L', options), '50 Bouteille 75 cL');
  assert.equal(stockText('fr', '50', 'L', { baseQuantity: '5' }), '50 en stock');
  assert.equal(stockText('en', '50', 'L', { baseQuantity: '5' }), '50 in stock');
});

test('valeurs : forme choisie selon l’unité et le contenu', () => {
  const plain = (n) => String(n);
  assert.equal(stockQuantityValues('2', 'piece', plain, { baseQuantity: '6' }).kind, 'piece');
  assert.equal(stockQuantityValues('2', 'kg', plain).kind, 'bulk');
  assert.equal(stockQuantityValues('2', 'kg', plain, { baseQuantity: 4, packagingName: 'Seau' }).kind, 'packaging');
  assert.equal(stockQuantityValues('2', 'kg', plain, { baseQuantity: 4 }).kind, 'plain');
});
