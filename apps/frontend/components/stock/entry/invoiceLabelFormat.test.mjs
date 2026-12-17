import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readLabelFormat } from './invoiceLabelFormat.ts';

const piece = { unit: 'piece', content: '1' };

test('quantité collée ou séparée, unité de vente correspondante', () => {
  assert.deepEqual(readLabelFormat('Seau de miel 5kg'), { unit: 'kg', content: '5' });
  assert.deepEqual(readLabelFormat('Seau de miel 5 kg'), { unit: 'kg', content: '5' });
  assert.deepEqual(readLabelFormat('Huile de nigelle 100 ml'), { unit: 'mL', content: '100' });
  assert.deepEqual(readLabelFormat('Sachet 250g'), { unit: 'g', content: '250' });
  assert.deepEqual(readLabelFormat('Bidon 1 L'), { unit: 'L', content: '1' });
  assert.deepEqual(readLabelFormat('Coupon de lin 3 m'), { unit: 'm', content: '3' });
});

test('casse indifférente : ML, Kg, l', () => {
  assert.deepEqual(readLabelFormat('HUILE DE NIGELLE 100 ML'), { unit: 'mL', content: '100' });
  assert.deepEqual(readLabelFormat('Seau 5 Kg'), { unit: 'kg', content: '5' });
  assert.deepEqual(readLabelFormat('Bidon 5l'), { unit: 'L', content: '5' });
});

test('virgule ou point décimal, au plus 3 décimales, sans calcul en flottant', () => {
  assert.deepEqual(readLabelFormat('Café 1,5 kg'), { unit: 'kg', content: '1.5' });
  assert.deepEqual(readLabelFormat('Café 1.5kg'), { unit: 'kg', content: '1.5' });
  assert.deepEqual(readLabelFormat('Safran 0,125 kg'), { unit: 'kg', content: '0.125' });
  assert.deepEqual(readLabelFormat('Bidon 0,1 L'), { unit: 'L', content: '0.1' });
  assert.deepEqual(readLabelFormat('Safran 0,1255 kg'), piece);
  assert.deepEqual(readLabelFormat('Seau 0 kg'), piece);
});

test('un nombre de colis après la quantité est ignoré', () => {
  assert.deepEqual(readLabelFormat('Pot 500 g x24'), { unit: 'g', content: '500' });
  assert.deepEqual(readLabelFormat('Pot 500gx24'), { unit: 'g', content: '500' });
  assert.deepEqual(readLabelFormat('Pot 500 g X 24'), { unit: 'g', content: '500' });
});

test('aucune quantité : une pièce de contenu 1', () => {
  assert.deepEqual(readLabelFormat('Panier osier'), piece);
  assert.deepEqual(readLabelFormat('REF-4412 Panier osier 3760001234567'), piece);
  assert.deepEqual(readLabelFormat('Bougie x6'), piece);
  assert.deepEqual(readLabelFormat('5 lots de bougies'), piece);
  assert.deepEqual(readLabelFormat(''), piece);
});

test('deux quantités : une pièce de contenu 1', () => {
  assert.deepEqual(readLabelFormat('Pot 2 x 500 g'), piece);
  assert.deepEqual(readLabelFormat('Pack 6×1L'), piece);
  assert.deepEqual(readLabelFormat('Seau 1 kg + 500 g'), piece);
});

test('cl et dl lus en litres, mg en grammes, par décalage exact de la virgule', () => {
  assert.deepEqual(readLabelFormat('Huile 75 cl'), { unit: 'L', content: '0.75' });
  assert.deepEqual(readLabelFormat('Soda 33 cl'), { unit: 'L', content: '0.33' });
  assert.deepEqual(readLabelFormat('Vinaigre 2 dl'), { unit: 'L', content: '0.2' });
  assert.deepEqual(readLabelFormat('Poudre 500 mg'), { unit: 'g', content: '0.5' });
  assert.deepEqual(readLabelFormat('Gélule 1 mg'), { unit: 'g', content: '0.001' });
  assert.deepEqual(readLabelFormat('Sirop 1,5 cl'), { unit: 'L', content: '0.015' });
  assert.deepEqual(readLabelFormat('Bidon 150 cl'), { unit: 'L', content: '1.5' });
  assert.deepEqual(readLabelFormat('Bouteille 100cl'), { unit: 'L', content: '1' });
  assert.deepEqual(readLabelFormat('Sachet 1500 mg'), { unit: 'g', content: '1.5' });
  assert.deepEqual(readLabelFormat('Carafe 10 dl'), { unit: 'L', content: '1' });
});

test('plus de 3 décimales après conversion : une pièce, sans arrondi', () => {
  assert.deepEqual(readLabelFormat('Safran 0,5 mg'), piece);
  assert.deepEqual(readLabelFormat('Arôme 0,25 cl'), piece);
});

test('cm et mm ignorés : une pièce de contenu 1', () => {
  assert.deepEqual(readLabelFormat('Ruban 15 cm'), piece);
  assert.deepEqual(readLabelFormat('Câble 8 mm'), piece);
});
