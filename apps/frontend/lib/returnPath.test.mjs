import { test } from 'node:test';
import assert from 'node:assert/strict';
import { customizeHref, returnTarget, safeReturnPath } from './returnPath.ts';

const id = '3f2a9c1e-5b7d-4e2f-9a8b-1c2d3e4f5a6b';

test('pages internes de la facturation acceptées', () => {
  for (const path of ['/invoices', '/quotes', '/invoices/new', '/quotes/new', `/invoices/${id}/edit`, `/invoices/${id}/preview`, `/quotes/${id}/preview`]) {
    assert.equal(safeReturnPath(path), path);
  }
});

test('adresses externes et chemins détournés refusés', () => {
  for (const path of [
    null, undefined, '', 'https://evil.example', '//evil.example', '/\\evil.example', '\\\\evil.example',
    'javascript:alert(1)', '/invoices/../settings', `/invoices/${id}/edit?x=1`, `/invoices/${id}/edit#x`,
    `/invoices/${id}`, '/settings', '/invoices/', ` /invoices`, `/invoices/${id.toUpperCase()}/edit`,
    `/invoices/${id}/edit\n`, '/invoices//evil.example', `https://evil.example/invoices/${id}/edit`,
  ]) {
    assert.equal(safeReturnPath(path), null, String(path));
  }
});

test('lien des réglages : retour encodé, rien si le chemin est refusé', () => {
  assert.equal(customizeHref(`/invoices/${id}/edit`), `/settings/invoices?return=%2Finvoices%2F${id}%2Fedit`);
  assert.equal(customizeHref('//evil.example'), '/settings/invoices');
});

test('cible du retour : document ou liste', () => {
  assert.equal(returnTarget(`/invoices/${id}/preview`), 'invoice');
  assert.equal(returnTarget('/quotes/new'), 'quote');
  assert.equal(returnTarget('/invoices'), 'invoices');
  assert.equal(returnTarget('/quotes'), 'quotes');
});
