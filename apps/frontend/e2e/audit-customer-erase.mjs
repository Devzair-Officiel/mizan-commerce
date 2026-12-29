/**
 * Audit de l'effacement d'un client (RGPD) depuis sa fiche, à 1440px et 360px, clair et sombre,
 * français et arabe : menu « ⋯ », résumé (ce qui disparaît, ce qui reste, impayés), focus sur
 * « Annuler », mauvais mot de passe et blocage (réponses simulées : aucun échec compté sur le
 * compte d'audit), effacement réel, puis « Client supprimé » traduit, sans lien vers la fiche.
 * Un client, une note et une commande impayée sont créés à chaque configuration. L'effacement est
 * définitif : seule la commande reste, annulée à la fin.
 */
import { BASE, PASSWORD, VIEWPORTS, createReport, inMatrix, launch, openSession } from './lib/session.mjs';
import { fmt, msg } from './lib/messages.mjs';
import { nestedInteractive } from './lib/watch.mjs';
import { api } from './lib/products.mjs';
import { isFocused, visibleButton } from './lib/form.mjs';

const report = createReport();
const ERASURE = /\/api\/proxy\/customers\/[0-9a-f-]{36}\/erasure\/?$/;
const shown = (locator) => locator.first().waitFor({ state: 'visible', timeout: 8000 }).then(() => true, () => false);
const visibleText = (scope, text) => scope.getByText(text, { exact: true }).filter({ visible: true });

async function create(page, name) {
  const customer = await api(page, 'customers/', { method: 'POST', data: { name, phone: '+33612345678' } });
  await api(page, 'notes/', { method: 'POST', data: { customer: customer.id, content: 'Audit effacement' } });
  const order = await api(page, 'orders/', {
    method: 'POST',
    data: { customer: customer.id, payment_status: 'unpaid', items: [{ product_name: 'Audit effacement', quantity: 1, unit_price: '12.00' }] },
  });
  return { customer, order };
}

/** Menu « ⋯ » de la fiche → « Effacer le client » (entrée de menu sur desktop, bouton du panneau sur mobile). */
async function openDialog(page, t, name) {
  await visibleButton(page, t('ui.detail.more_actions')).click();
  const label = t('customers.detail.erase.action');
  await page.getByRole('menuitem', { name: label, exact: true }).or(page.getByRole('button', { name: label, exact: true }))
    .filter({ visible: true }).click();
  const dialog = page.getByRole('dialog').filter({ hasText: name });
  await dialog.waitFor();
  return dialog;
}

async function checkSummary(page, dialog, label, locale, order) {
  const t = (key) => msg(locale, `customers.detail.erase.${key}`);
  report.check(await shown(visibleText(dialog, fmt(locale, 'customers.detail.erase.counts.notes', { count: 1 })))
    && await shown(visibleText(dialog, t('kept_invoices'))), `${label} : résumé, une note supprimée, factures conservées`);
  const unpaid = await dialog.locator('[data-erase-unpaid]').innerText();
  report.check(unpaid.includes(order.order_number) || unpaid.toUpperCase().includes(order.order_number.toUpperCase()),
    `${label} : commande impayée signalée (${order.order_number})`);
  const cancel = dialog.getByRole('button', { name: t('cancel'), exact: true });
  report.check(await isFocused(cancel), `${label} : focus sur « Annuler » à l'ouverture`);
  const box = await dialog.boundingBox();
  const size = page.viewportSize();
  report.check(box.x >= 0 && box.y >= 0 && box.x + box.width <= size.width && box.y + box.height <= size.height,
    `${label} : fenêtre entièrement dans l'écran`);
  const heights = await dialog.locator('form button[type=submit], form input').evaluateAll((els) => els.map((el) => el.getBoundingClientRect().height));
  report.check(heights.every((h) => h >= 43.5), `${label} : champ et bouton d'au moins 44 px (${heights.join(', ')})`);
}

/** Champ vide, puis 400 et 429 simulés : message traduit, client toujours là. */
async function checkErrors(page, ctx, dialog, label, locale) {
  const t = (key) => msg(locale, `customers.detail.erase.${key}`);
  const input = dialog.locator('input[name=password]');
  const submit = dialog.getByRole('button', { name: t('submit'), exact: true });
  const simulated = { status: 400, json: { detail: 'Audit', errors: { password: ['Audit'] } }, calls: 0 };
  await ctx.route(ERASURE, (route) => {
    if (route.request().method() !== 'POST') return route.continue();
    simulated.calls += 1;
    return route.fulfill({ status: simulated.status, json: simulated.json });
  });
  await submit.click();
  report.check(await shown(visibleText(dialog, t('password_required'))) && simulated.calls === 0, `${label} : mot de passe obligatoire, aucun appel`);
  await input.fill('mauvais');
  await submit.click();
  report.check(await shown(visibleText(dialog, t('password_wrong'))) && await isFocused(input)
    && await input.getAttribute('aria-invalid') === 'true', `${label} : mot de passe incorrect, sous le champ, focus rendu`);
  simulated.status = 429;
  simulated.json = { detail: 'Audit', code: 'too_many_attempts', retry_after: 900 };
  await submit.click();
  report.check(await shown(visibleText(dialog, t('too_many_attempts'))), `${label} : trop de tentatives, message traduit`);
  await ctx.unroute(ERASURE);
  await input.fill(PASSWORD);
  await submit.click();
}

async function checkErased(page, label, locale, { customer, order }) {
  const erased = msg(locale, 'customers.erased_name');
  await page.waitForURL(`${BASE}/customers`);
  report.check(await shown(page.getByText(msg(locale, 'customers.detail.erase.done'), { exact: true })), `${label} : retour à la liste, « Client effacé »`);
  const status = (await page.request.get(`${BASE}/api/proxy/customers/${customer.id}/`)).status();
  report.check(status === 404, `${label} : la fiche n'existe plus (${status})`);
  const main = page.locator('main');
  await page.goto(`${BASE}/orders`);
  report.check(await shown(visibleText(main, erased)) && !(await main.innerText()).includes(customer.name), `${label} : liste des commandes, « ${erased} »`);
  await page.goto(`${BASE}/orders/${order.id}`);
  report.check(await shown(visibleText(main, erased)) && await page.locator(`a[href="/customers/${customer.id}"]`).count() === 0,
    `${label} : détail de la commande, « ${erased} », aucun lien vers la fiche`);
  await page.goto(`${BASE}/orders/${order.id}/edit`);
  report.check(await shown(visibleText(main, erased)), `${label} : modification de la commande, « ${erased} »`);
  await visibleButton(page, msg(locale, 'orders.new.increase_aria')).first().click();
  // Sur desktop, le nom accessible du bouton contient aussi le total.
  await page.getByRole('button', { name: msg(locale, 'orders.edit.submit_label') }).filter({ visible: true }).click();
  await page.waitForURL(`${BASE}/orders/${order.id}`);
  await page.waitForLoadState('networkidle');
  const saved = await api(page, `orders/${order.id}/`);
  report.check(Number(saved.items[0].quantity) === 2 && saved.customer === customer.id && saved.customer_is_erased,
    `${label} : quantité modifiée et enregistrée, commande toujours rattachée au client effacé`);
}

const browser = await launch();
try {
  for (const viewport of VIEWPORTS) {
    const { ctx, page, watch, setLocale, setTheme } = await openSession(browser, viewport);
    page.on('dialog', (dialog) => dialog.accept());
    for (const locale of ['fr', 'ar']) for (const theme of ['light', 'dark']) {
      if (!inMatrix(viewport, locale, theme)) continue;
      const label = `${viewport.name}px ${locale} ${theme === 'dark' ? 'sombre' : 'clair'}`;
      console.log(`\n=== ${label}`);
      await setLocale(locale);
      setTheme(theme);
      watch.setLabel(label);
      const before = watch.problems.length;
      const nested = [];
      let created = null;
      try {
        created = await create(page, `Audit effacement ${Date.now()}`);
        await page.goto(`${BASE}/customers/${created.customer.id}`);
        await page.waitForLoadState('networkidle');
        const dialog = await openDialog(page, (key) => msg(locale, key), created.customer.name);
        await checkSummary(page, dialog, label, locale, created.order);
        nested.push(...await nestedInteractive(page));
        await page.screenshot({ path: `results/customer-erase-${viewport.name}-${locale}-${theme}.png` });
        await checkErrors(page, ctx, dialog, label, locale);
        await checkErased(page, label, locale, created);
      } catch (error) {
        report.check(false, `${label} : parcours interrompu — ${error.message.split('\n')[0]}`);
      } finally {
        await ctx.unroute(ERASURE);
        if (created) await api(page, `orders/${created.order.id}/status/`, { method: 'POST', data: { status: 'cancelled' } });
      }
      // Seules erreurs attendues : les réponses 400 et 429 simulées ci-dessus.
      const issues = watch.problems.slice(before).filter((p) => !(/status of 4(00|29)/.test(p) && p.includes('/erasure')));
      const problems = [...issues, ...nested.map((n) => `imbriqué : ${n}`)];
      report.check(problems.length === 0, `${label} : console propre, aucun élément imbriqué${problems.map((p) => `\n      ${p}`).join('')}`);
    }
    await ctx.close();
  }
} finally {
  await browser.close();
}
report.finish();
