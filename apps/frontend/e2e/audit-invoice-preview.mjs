/**
 * Aperçu avant émission (URS-110) : carte de première facture, « Prévisualiser », vérification en tête,
 * document du serveur sans numéro, « Modifier » sans perte, « Personnaliser » avec retour, émission.
 * La facture n'est émise qu'à la dernière configuration : la carte y est vue présente, puis absente.
 */
import { mkdir } from 'node:fs/promises';
import { BASE, INVOICE_PREVIEW_EMAIL, VIEWPORTS, createReport, inMatrix, launch, openSession } from './lib/session.mjs';
import { fmt, msg } from './lib/messages.mjs';
import { allResults, api } from './lib/products.mjs';
import { issuedActions } from './lib/issued.mjs';
import { nestedInteractive } from './lib/watch.mjs';

const report = createReport();
const browser = await launch();
const text = (locale, key, values) => fmt(locale, `invoices.${key}`, { doc: 'invoice', ...values });
const visible = locator => locator.filter({ visible: true });
const LINE = { description: 'Ourlet de rideau', unit: 'pièce', quantity: '2', unit_price_ht: '40.00' };
// Libellés du PDF (pdf_labels.py) : langue du compte d'audit (français), quelle que soit celle de l'interface.
const PDF = { watermark: 'APERÇU', pending: "Numéro attribué à l'émission" };
const NUMBER = /\bfact-\d{6}-\d{4}\b/;
const CONFIGS = VIEWPORTS.flatMap(v => ['fr', 'ar'].flatMap(l => ['light', 'dark'].filter(t => inMatrix(v, l, t)).map(t => `${v.name} ${l} ${t}`)));
let marc;
let empty;

/** Seed : un brouillon complet (Marc Dupuis) et un vide, aucune facture émise, informations du vendeur à compléter. */
async function setup(page) {
  [marc] = (await api(page, 'customers/?search=Marc%20Dupuis')).results;
  const drafts = (await allResults(page, 'invoices/')).filter(i => i.status === 'draft');
  empty = drafts.find(d => !d.customer && !d.lines.length);
  const { has_issued: issued, missing } = await api(page, 'invoices/onboarding/');
  report.check(drafts.length === 2 && !!empty && !issued && missing.length > 0, 'seed : deux brouillons, aucune facture émise, informations à compléter');
}

async function goto(page, path) {
  await page.goto(`${BASE}${path}`);
  await page.waitForLoadState('networkidle');
}

const priceInput = (page, locale) => page.getByLabel(text(locale, 'editor.line.unit_price'), { exact: true });
const priceValue = async (page, locale) => Number((await priceInput(page, locale).inputValue()).replace(',', '.'));
const layoutOk = async page => await page.evaluate(() => document.scrollingElement.scrollWidth <= innerWidth) && (await nestedInteractive(page)).length === 0;

/** Carte de première facture : manques lus sur le serveur, liens vers les réglages avec retour ; absente après la première émission. */
async function checkCard(page, locale, label, path, expected) {
  await goto(page, path);
  const card = page.locator('[data-invoice-onboarding]');
  if (!expected) {
    report.check(await card.count() === 0, `${label} : ${path}, carte de première facture absente après la première émission`);
    return;
  }
  await card.waitFor();
  const { missing, branding } = await api(page, 'invoices/onboarding/');
  const content = await card.innerText();
  const hrefs = await card.locator('a').evaluateAll(links => links.map(a => a.getAttribute('href')));
  const top = path.endsWith('/edit') ? (await card.boundingBox()).y < (await page.locator('#invoice-customer').boundingBox()).y : true;
  report.check(top && content.includes(text(locale, 'onboarding.title'))
    && missing.every(code => content.includes(text(locale, 'editor.check.issue_title', { code })))
    && content.includes(text(locale, 'onboarding.customize_body', { branding: branding ? 'yes' : 'no' }))
    && hrefs.length === 2 && hrefs.every(h => h === `/settings/invoices?return=${encodeURIComponent(path)}`),
  `${label} : ${path}, carte de première facture (${missing.join(', ')}), liens vers les réglages avec retour`);
}

/** « Masquer » : la carte disparaît pour la session, et revient dans une nouvelle tant qu'aucune facture n'est émise. */
async function checkDismiss(page, label) {
  const card = page.locator('[data-invoice-onboarding]');
  await page.locator('[data-onboarding-dismiss]').click();
  await card.waitFor({ state: 'detached' });
  await page.reload();
  await page.waitForLoadState('networkidle');
  const hidden = await card.count() === 0;
  await page.evaluate(() => sessionStorage.clear());
  await page.reload();
  report.check(hidden && await card.waitFor().then(() => true, () => false), `${label} : carte masquée pour la session, de retour dans une nouvelle`);
}

/** Aperçu chargé : vérification et pages (images décodées, texte du PDF). */
async function loaded(page) {
  const checks = page.locator('[data-preview-checks]');
  const pages = page.locator('[data-preview-pages]');
  await Promise.all([checks.waitFor(), pages.waitFor()]);
  const images = await pages.locator('img').evaluateAll(imgs => imgs.length > 0 && imgs.every(i => i.complete && i.naturalWidth > 0));
  const body = (await page.locator('[data-preview-text]').allTextContents()).join('\n');
  return { checks, pages, images, body };
}

/** « Prévisualiser » : la dernière frappe enregistrée, la vérification en tête, puis le document du serveur sans numéro. */
async function checkPreview(page, locale, label, draft) {
  await priceInput(page, locale).fill('52');
  await visible(page.getByRole('button', { name: text(locale, 'editor.summary.preview'), exact: true })).click();
  await page.waitForURL(url => url.pathname === `/invoices/${draft.id}/preview`);
  const { checks, pages, images, body } = await loaded(page);
  const saved = await api(page, `invoices/${draft.id}/`);
  report.check(saved.lines[0].unit_price_ht === '52.00' && await checks.getAttribute('data-preview-checks') !== 'blocking'
    && (await checks.boundingBox()).y < (await pages.boundingBox()).y && await visible(page.locator('[data-preview-issue]')).isEnabled(),
  `${label} : aperçu, saisie enregistrée, vérification en tête, « ${text(locale, 'preview.issue')} » actif`);
  report.check(images && ['Marc Dupuis', LINE.description, '52,00', PDF.watermark, PDF.pending].every(s => body.includes(s)) && !NUMBER.test(body)
    && await page.getByText(text(locale, 'preview.number_pending'), { exact: true }).isVisible(),
  `${label} : document du serveur (client, ligne, prix saisi, marqué « ${PDF.watermark} »), aucun numéro`);
  const heights = await visible(page.locator('[data-preview-issue], [data-preview-edit]')).evaluateAll(b => b.map(e => e.getBoundingClientRect().height));
  report.check(await layoutOk(page) && heights.length === 2 && heights.every(h => h >= 44),
    `${label} : aperçu sans largeur débordante ni élément interactif imbriqué, boutons d'action de 44 px (${heights.join(', ')})`);
  await page.screenshot({ path: `results/invoice-preview-${label.replaceAll(' ', '-')}.png`, fullPage: true });
  return body;
}

/** « Modifier » : retour à l'éditeur, saisie conservée. */
async function checkEdit(page, locale, label, draft) {
  await visible(page.locator('[data-preview-edit]')).click();
  await page.waitForURL(url => url.pathname === `/invoices/${draft.id}/edit`);
  await page.waitForLoadState('networkidle');
  report.check(await priceValue(page, locale) === 52, `${label} : « ${text(locale, 'preview.edit')} » ramène à l'éditeur, saisie conservée`);
}

/**
 * Nouvelle facture saisie dans l'éditeur, puis « Prévisualiser » : l'entrée d'historique de `/new`, dont l'URL
 * est devenue celle du brouillon, est retrouvée remplie par « Modifier » comme par le retour du navigateur.
 */
async function checkEditFromNew(page, locale, label) {
  await goto(page, '/invoices');
  await visible(page.getByRole('link', { name: text(locale, 'list.create'), exact: true })).click();
  await page.waitForURL(url => url.pathname === '/invoices/new');
  await page.waitForLoadState('networkidle');
  const description = page.getByRole('combobox', { name: text(locale, 'editor.line.description'), exact: true });
  await description.fill('Retouche express');
  await priceInput(page, locale).fill('30');
  const kept = async how => {
    await visible(page.getByRole('button', { name: text(locale, 'editor.summary.preview'), exact: true })).click();
    await page.waitForURL(url => /^\/invoices\/[0-9a-f-]{36}\/preview$/.test(url.pathname));
    await page.locator('[data-preview-pages]').waitFor();
    const id = new URL(page.url()).pathname.split('/')[2];
    await how();
    await page.waitForURL(url => url.pathname === `/invoices/${id}/edit`);
    await page.waitForLoadState('networkidle');
    return await description.inputValue() === 'Retouche express' && await priceValue(page, locale) === 30;
  };
  report.check(await kept(() => visible(page.locator('[data-preview-edit]')).click()),
    `${label} : nouvelle facture, « ${text(locale, 'preview.edit')} » après l'aperçu, saisie retrouvée`);
  report.check(await kept(() => page.goBack()), `${label} : nouvelle facture, retour du navigateur après l'aperçu, saisie retrouvée`);
}

/** Réglages de facture ouverts avec retour vers `back` ; leur bouton retour y ramène. */
async function returnFromSettings(page, locale, back) {
  await page.waitForURL(url => url.pathname === '/settings/invoices' && url.searchParams.get('return') === back);
  await page.waitForLoadState('networkidle');
  const name = fmt(locale, 'invoice_settings.back_document', { target: 'invoice' });
  await visible(page.getByRole('button', { name, exact: true })).click();
  await page.waitForURL(url => url.pathname === back);
  await page.waitForLoadState('networkidle');
}

/** « Personnaliser » depuis l'éditeur (saisie enregistrée avant de partir), puis depuis l'aperçu ; retour à chaque fois. */
async function checkCustomize(page, locale, label, draft) {
  const edit = `/invoices/${draft.id}/edit`;
  const name = text(locale, 'editor.customize');
  await priceInput(page, locale).fill('55');
  if (page.viewportSize().width >= 1024) await visible(page.getByRole('link', { name, exact: true })).click();
  else {
    await visible(page.getByRole('button', { name: msg(locale, 'ui.detail.more_actions'), exact: true })).click();
    await page.getByRole('button', { name, exact: true }).click();
  }
  await page.waitForURL(url => url.pathname === '/settings/invoices');
  const saved = (await api(page, `invoices/${draft.id}/`)).lines[0].unit_price_ht === '55.00';
  await returnFromSettings(page, locale, edit);
  report.check(saved && await priceValue(page, locale) === 55, `${label} : « ${name} » depuis l'éditeur, saisie enregistrée et retrouvée au retour`);
  await visible(page.getByRole('button', { name: text(locale, 'editor.summary.preview'), exact: true })).click();
  await page.waitForURL(url => url.pathname === `/invoices/${draft.id}/preview`);
  await visible(page.getByRole('link', { name: text(locale, 'preview.customize'), exact: true })).click();
  await returnFromSettings(page, locale, `/invoices/${draft.id}/preview`);
  const { body } = await loaded(page);
  report.check(body.includes('55,00'), `${label} : « ${text(locale, 'preview.customize')} » depuis l'aperçu, retour à l'aperçu`);
}

/** Brouillon vide ouvert directement en aperçu : points bloquants, émission désactivée, « Compléter » et « Modifier » vers l'éditeur. */
async function checkBlocking(page, locale, label) {
  await goto(page, `/invoices/${empty.id}/preview`);
  const { checks } = await loaded(page);
  const blocking = await checks.locator('[data-level="blocking"]').evaluateAll(items => items.map(i => i.dataset.issue));
  const complete = checks.locator('[data-issue="no_customer"]').getByRole('link', { name: text(locale, 'editor.check.complete'), exact: true });
  report.check(await checks.getAttribute('data-preview-checks') === 'blocking' && ['no_lines', 'no_customer'].every(c => blocking.includes(c))
    && await visible(page.locator('[data-preview-issue]')).isDisabled()
    && await complete.getAttribute('href') === `/invoices/${empty.id}/edit?focus=customer`,
  `${label} : brouillon vide, points bloquants, « ${text(locale, 'preview.issue')} » désactivé, « Compléter » vers le client`);
  await visible(page.locator('[data-preview-edit]')).click();
  const back = await page.waitForURL(url => url.pathname === `/invoices/${empty.id}/edit`).then(() => true, () => false);
  report.check(back, `${label} : « ${text(locale, 'preview.edit')} » sans historique, retour à l'éditeur`);
}

/**
 * Écran « Facture émise » : numéro et total affichés, PDF préparé (téléchargement actif, une seule requête),
 * « E-mail » actif qui ouvre la feuille d'envoi (quotas, aucun pied ; refermée sans envoyer),
 * partage seulement sur téléphone, boutons dans l'ordre du lot 11b (lib/issued.mjs), aucun envoi au client annoncé.
 */
async function checkIssuedScreen(page, locale, label, issued) {
  const screen = page.locator('[data-issued-screen="invoice"]');
  await screen.waitFor();
  const download = visible(page.locator('[data-issued-download]'));
  await page.waitForFunction(el => !el.disabled, await download.elementHandle());
  const mobile = page.viewportSize().width < 1024;
  const content = await screen.innerText();
  const email = visible(page.locator('[data-issued-email]'));
  const actions = await issuedActions(page);
  report.check(content.includes(issued.number) && await email.isEnabled()
    && await download.isEnabled() && await page.locator('[data-issued-share]').count() <= (mobile ? 1 : 0),
  `${label} : écran émis, numéro affiché, PDF prêt, « E-mail » actif`);
  report.check(actions.ok, `${label} : boutons de l'écran émis dans l'ordre (${actions.order.join(', ')})`);
  await email.click();
  const sheet = page.getByRole('dialog', { name: text(locale, 'email.title'), exact: true });
  const opened = await sheet.locator('[data-email-form]').waitFor({ timeout: 10000 }).then(() => true, () => false);
  report.check(opened && await sheet.locator('[data-email-quota]').count() === 1 && await sheet.locator('[data-email-footer]').count() === 0,
    `${label} : « E-mail » ouvre la feuille « ${text(locale, 'email.title')} », quotas affichés, aucun pied`);
  await page.keyboard.press('Escape');
  await sheet.waitFor({ state: 'detached' });
  await visible(page.locator('[data-issued-open]')).click();
  await page.waitForURL(url => url.pathname === `/invoices/${issued.id}`);
}

/** Émission depuis l'aperçu : écran « Facture émise », numéro absent de l'aperçu ; la carte de première facture disparaît. */
async function checkIssue(page, locale, label, draft, body) {
  await goto(page, `/invoices/${draft.id}/preview`);
  await loaded(page);
  await visible(page.locator('[data-preview-issue]')).click();
  await page.waitForURL(url => url.pathname === `/invoices/${draft.id}/issued`);
  const issued = await api(page, `invoices/${draft.id}/`);
  report.check(issued.status === 'issued' && NUMBER.test(issued.number) && !body.includes(issued.number) && issued.lines[0].unit_price_ht === '55.00',
    `${label} : facture émise depuis l'aperçu (${issued.number}), écran « Facture émise » affiché`);
  await checkIssuedScreen(page, locale, label, issued);
  await checkCard(page, locale, label, '/invoices', false);
  await checkCard(page, locale, label, `/invoices/${empty.id}/edit`, false);
}

try {
  await mkdir('results', { recursive: true });
  for (const viewport of VIEWPORTS) {
    const { page, ctx, watch, setLocale, setTheme } = await openSession(browser, viewport, { email: INVOICE_PREVIEW_EMAIL });
    try {
      if (!marc) await setup(page);
      for (const locale of ['fr', 'ar']) for (const theme of ['light', 'dark']) {
        if (!inMatrix(viewport, locale, theme)) continue;
        const label = `${viewport.name} ${locale} ${theme}`;
        watch.setLabel(label);
        await setLocale(locale); setTheme(theme);
        await checkCard(page, locale, label, '/invoices', true);
        await checkDismiss(page, label);
        const draft = await api(page, 'invoices/drafts/', { method: 'POST', data: { customer: marc.id, payment_terms_days: 30, lines: [LINE] } });
        await checkCard(page, locale, label, `/invoices/${draft.id}/edit`, true);
        const body = await checkPreview(page, locale, label, draft);
        await checkEdit(page, locale, label, draft);
        await checkCustomize(page, locale, label, draft);
        await checkEditFromNew(page, locale, label);
        await checkBlocking(page, locale, label);
        if (label === CONFIGS.at(-1)) await checkIssue(page, locale, label, draft, body);
      }
    } finally {
      report.check(watch.problems.length === 0, `${viewport.name} : console propre${watch.problems.map(p => `\n      ${p}`).join('')}`);
      await ctx.close();
    }
  }
} finally { await browser.close(); }
report.finish();
