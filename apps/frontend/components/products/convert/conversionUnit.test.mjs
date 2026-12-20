import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readLabelFormat } from '../../stock/entry/invoiceLabelFormat.ts';
import { initialPoolUnit } from './conversionUnit.ts';

/** Formats en vente : [nom, unité de vente] ; `false` en troisième pour un format retiré de la vente. */
const formats = (...rows) => rows.map(([packaging_name, unit = 'piece', is_active = true]) => ({ packaging_name, unit, is_active }));
const unit = (...rows) => initialPoolUnit(formats(...rows), readLabelFormat);

test('seaux vendus à la pièce, poids dans le nom : kg', () => {
  assert.equal(unit(['Seau 4 kg'], ['Seau 7 kg'], ['Seau 23 kg']), 'kg');
});

test('volume dans le nom, cl ramené au litre par la lecture du libellé : L ; ml : mL ; mg : g', () => {
  assert.equal(unit(['Bouteille 75 cl'], ['Bouteille 1,5 L']), 'L');
  assert.equal(unit(['Flacon 100 ml'], ['Flacon 250 ml']), 'mL');
  assert.equal(unit(['Gélule 500 mg']), 'g');
});

test('premier format en vente qui se lit comme un poids ou un volume', () => {
  assert.equal(unit(['Pot'], ['Sachet 250 g'], ['Seau 5 kg']), 'g');
  assert.equal(unit(['Sachet 250 g', 'piece', false], ['Seau 5 kg']), 'kg');
});

test('boîte de 6, boîte de 12, pièce seule : pièce', () => {
  assert.equal(unit(['Pièce'], ['Boîte de 6'], ['Boîte de 12']), 'piece');
});

test('noms sans quantité, tous à la pièce : pièce ; longueur ou « 2 x 500 g » ne comptent pas', () => {
  assert.equal(unit(['Petit'], ['Grand']), 'piece');
  assert.equal(unit(['Coupon 3 m'], ['Lot 2 x 500 g']), 'piece');
});

test('article mixte sans quantité dans les noms : unité du format mesuré', () => {
  assert.equal(unit(['Pièce'], ['Boîte de 6'], ['Vrac', 'kg']), 'kg');
  assert.equal(unit(['Gourde'], ['Au litre', 'L']), 'L');
});

test('mesuré seulement en longueur : kg à défaut', () => {
  assert.equal(unit(['Pièce'], ['Au mètre', 'm']), 'kg');
});
