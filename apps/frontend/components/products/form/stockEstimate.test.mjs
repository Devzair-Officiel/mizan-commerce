import { test } from 'node:test';
import assert from 'node:assert/strict';
import { formatsInStock } from './stockEstimate.ts';

test('estimation en millièmes entiers, comme l’API', () => {
  assert.equal(formatsInStock(0.3, 0.1), 3);
  assert.equal(formatsInStock(100, 7), 14);
  assert.equal(formatsInStock(100, 23), 4);
  assert.equal(formatsInStock(0.999, 1), 0);
});

test('rien sans stock positif ni contenu positif', () => {
  assert.equal(formatsInStock(null, 4), null);
  assert.equal(formatsInStock(0, 4), null);
  assert.equal(formatsInStock(-2, 4), null);
  assert.equal(formatsInStock(100, null), null);
  assert.equal(formatsInStock(100, 0), null);
});
