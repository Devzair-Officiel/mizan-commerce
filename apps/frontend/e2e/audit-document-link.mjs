/**
 * Partage d'une facture ou d'un devis par lien (lot 11b), sur la boutique d'audit (Boutique), une facture
 * émise et un devis envoyé repris ou créés (lib/documents-plan.mjs) :
 * - écran « Facture émise » : E-mail, WhatsApp, (Partager le PDF sur téléphone), puis Télécharger et
 *   Copier le lien, dans cet ordre ;
 * - « WhatsApp » : fenêtre ouverte dès le geste (squelette tant que le lien se crée), au message du serveur
 *   (lien compris) et au texte d'aide, « Ouvrir WhatsApp » vers wa.me au numéro du client ; « Copier le lien » :
 *   lien dans le presse-papiers, texte d'aide ;
 * - refus simulés depuis le menu « ⋯ » du détail : 10 liens actifs (409 `share_link_limit`), limite par
 *   minute (429) ;
 * - vrai lien (API) : `/d/<jeton>` rend le PDF, sans référent ni indexation ; « Désactiver les liens
 *   partagés », en rouge après le séparateur du menu, le coupe après confirmation (404) et disparaît du menu ;
 * - devis : ordre des boutons de « Devis envoyé » et entrées du menu ; en Découverte (formule réécrite
 *   dans `/subscriptions/current/`), WhatsApp et Copier le lien ouvrent la carte Solo sans créer de lien.
 * Les créations depuis l'interface sont simulées ; le seul vrai lien est désactivé par l'audit.
 */
import { BASE, VIEWPORTS, createReport, inMatrix, launch, openSession } from './lib/session.mjs';
import { fmt, msg } from './lib/messages.mjs';
import { documentsForPlan } from './lib/documents-plan.mjs';
import { issuedActions } from './lib/issued.mjs';
import { api } from './lib/products.mjs';
import { animationsDone } from './lib/wait.mjs';

const report = createReport();
const visible = locator => locator.filter({ visible: true });
const t = (locale, key, values) => fmt(locale, `invoices.share.${key}`, values);
const LINKS = /\/api\/proxy\/document-links\/$/;
const PHONE = '+212612345678';
const FAKE_URL = `${BASE}/d/${'x'.repeat(43)}`;
const expectedNoise = problem => /status of (409|429)/.test(problem) && /\/api\/proxy\/document-links\/\)/.test(problem);

/**
 * Création simulée (POST) : réponses de `state.replies`, dans l'ordre, après `state.delay` ms (squelette
 * observable) ; comptage et désactivation passent au serveur.
 */
async function routeLinks(ctx, state) {
  await ctx.route(LINKS, async route => {
    if (route.request().method() !== 'POST') return route.continue();
    state.posts.push(route.request().postDataJSON());
    const [status, json] = state.replies.shift() ?? [503, {}];
    if (state.delay) await new Promise(resolve => setTimeout(resolve, state.delay));
    return route.fulfill({ status, json });
  });
}

const created = number => [201, {
  url: FAKE_URL, expires_at: new Date(Date.now() + 90 * 86400 * 1000).toISOString(),
  message: `Bonjour, voici la facture ${number} : ${FAKE_URL}`, phone: PHONE,
}];

async function goto(page, path) {
  await page.goto(`${BASE}${path}`);
  await page.waitForLoadState('networkidle');
}

async function checkOrder(page, label, kind) {
  await page.locator(`[data-issued-screen="${kind}"]`).waitFor();
  const { order, ok } = await issuedActions(page);
  report.check(ok, `${label} : écran ${kind === 'invoice' ? '« Facture émise »' : '« Devis envoyé »'}, boutons dans l'ordre (${order.join(', ')})`);
}

async function close(page, sheet) {
  await page.keyboard.press('Escape');
  await sheet.waitFor({ state: 'detached' });
}

/**
 * « WhatsApp » : fenêtre ouverte avant la réponse (squelette, envoi désactivé), puis message du serveur avec
 * le lien, texte d'aide, wa.me au numéro du client avec le message.
 */
async function checkWhatsApp(page, locale, label, invoice, state) {
  state.replies = [created(invoice.number)];
  state.delay = 1500;
  const dialog = page.locator('[data-share-whatsapp]');
  try {
    // Sur téléphone, le clic de Playwright ne rend la main qu'après la réponse : la fenêtre se relève pendant le clic.
    const clicking = visible(page.locator('[data-issued-whatsapp]')).click();
    await dialog.waitFor();
    const busy = await dialog.locator('[aria-busy]').count();
    const disabled = await dialog.locator('[data-share-open-whatsapp]').isDisabled();
    report.check(busy > 0 && disabled,
      `${label} : « WhatsApp », fenêtre ouverte dès le geste, squelette et envoi désactivé tant que le lien se crée`);
    await clicking;
  } finally {
    state.delay = 0;
  }
  await animationsDone(dialog);
  const text = await dialog.getByRole('textbox', { name: t(locale, 'message_label'), exact: true }).inputValue();
  const help = (await dialog.locator('[data-share-help]').innerText()).trim();
  const popup = page.context().waitForEvent('page', { timeout: 8000 }).catch(() => null);
  await dialog.locator('[data-share-open-whatsapp]').click();
  const opened = await popup;
  const url = opened?.url() ?? '';
  await opened?.close();
  await dialog.waitFor({ state: 'detached' });
  const sent = new URL(url || 'about:blank').searchParams.get('text') ?? '';
  report.check(text.includes(FAKE_URL) && help === t(locale, 'help', { doc: 'invoice' }) && url.startsWith(`https://wa.me/${PHONE.slice(1)}?text=`) && sent === text
    && state.posts.at(-1)?.document_kind === 'invoice' && state.posts.at(-1)?.document_id === invoice.id,
  `${label} : « WhatsApp », message avec le lien, texte d'aide, « ${t(locale, 'open_whatsapp')} » → wa.me au numéro du client`);
}

/** « Copier le lien » : presse-papiers rempli, texte d'aide affiché. */
async function checkCopy(page, locale, label, invoice, state) {
  state.replies = [created(invoice.number)];
  await visible(page.locator('[data-issued-copy-link]')).click();
  const sheet = page.locator('[data-share-copied]:not([data-share-copied="loading"])');
  await sheet.waitFor();
  await animationsDone(sheet);
  const clipboard = await page.evaluate(() => navigator.clipboard.readText()).catch(() => '');
  const help = (await sheet.locator('[data-share-help]').innerText()).trim();
  report.check(await sheet.getAttribute('data-share-copied') === 'yes' && clipboard === FAKE_URL && help === t(locale, 'help', { doc: 'invoice' }),
    `${label} : « ${t(locale, 'copy')} », lien dans le presse-papiers, « ${t(locale, 'copied_title', { copied: 'yes' })} » et texte d'aide`);
  await close(page, page.getByRole('dialog', { name: t(locale, 'copied_title', { copied: 'yes' }), exact: true }));
}

/** Entrée `name` du menu « ⋯ » du détail (menu sur ordinateur, feuille de boutons sur téléphone). */
async function fromMenu(page, locale, name) {
  const mobile = page.viewportSize().width < 1024;
  await visible(page.getByRole('button', { name: msg(locale, 'ui.detail.more_actions'), exact: true })).click();
  const item = page.getByRole(mobile ? 'button' : 'menuitem', { name, exact: true });
  await item.first().waitFor();
  return item;
}

async function menuHas(page, locale, name) {
  const mobile = page.viewportSize().width < 1024;
  await visible(page.getByRole('button', { name: msg(locale, 'ui.detail.more_actions'), exact: true })).click();
  await page.getByRole(mobile ? 'button' : 'menuitem', { name: t(locale, 'whatsapp'), exact: true }).first().waitFor();
  const count = await page.getByRole(mobile ? 'button' : 'menuitem', { name, exact: true }).count();
  await page.keyboard.press('Escape');
  await page.getByRole(mobile ? 'button' : 'menuitem', { name: t(locale, 'whatsapp'), exact: true }).first().waitFor({ state: 'detached' }).catch(() => {});
  return count > 0;
}

/** Refus simulés depuis le menu : un message par cas (10 liens : renvoi au menu « ⋯ » de la facture), fenêtre refermée. */
async function checkRefusals(page, locale, label, invoice, state) {
  await goto(page, `/invoices/${invoice.id}`);
  for (const [gesture, status, code] of [['whatsapp', 409, 'share_link_limit'], ['copy', 429, 'throttled']]) {
    state.replies = [[status, status === 409 ? { detail: 'limit', code } : { detail: 'Request was throttled.' }]];
    await (await fromMenu(page, locale, t(locale, gesture))).click();
    const expected = code === 'share_link_limit' ? t(locale, 'limit', { doc: 'invoice' }) : t(locale, 'error', { code });
    const toast = page.locator('[data-sonner-toast]').filter({ hasText: expected });
    const shown = await toast.first().waitFor({ timeout: 5000 }).then(() => true, () => false);
    const closed = await page.locator('[data-share-whatsapp], [data-share-copied]').first()
      .waitFor({ state: 'detached', timeout: 5000 }).then(() => true, () => false);
    report.check(shown && closed, `${label} : menu « ${t(locale, gesture)} », ${status} ${code}, « ${expected} », fenêtre refermée`);
  }
}

/** Vrai lien : PDF servi par `/d/<jeton>`, désactivé depuis le menu après confirmation, puis 404. */
async function checkRevoke(page, locale, label, invoice) {
  const link = await api(page, 'document-links/', { method: 'POST', data: { document_kind: 'invoice', document_id: invoice.id } });
  const path = new URL(link.url).pathname;
  const before = await page.request.get(`${BASE}${path}`);
  const headers = before.headers();
  report.check(before.status() === 200 && headers['content-type'] === 'application/pdf' && headers['referrer-policy'] === 'no-referrer'
    && headers['x-robots-tag'] === 'noindex, nofollow' && headers['cache-control'] === 'private, no-store',
  `${label} : /d/<jeton> rend le PDF (${before.status()}), sans référent, ni indexation, ni cache`);
  const { active_count: count } = await api(page, `document-links/?document_kind=invoice&document_id=${invoice.id}`);
  await goto(page, `/invoices/${invoice.id}`);
  const entry = (await fromMenu(page, locale, t(locale, 'revoke'))).first();
  // Action destructrice : en rouge, après le séparateur du menu.
  const danger = await entry.evaluate(el => el.classList.contains('text-destructive')
    && el.previousElementSibling?.getAttribute('role') === 'separator');
  await entry.click();
  const dialog = page.getByRole('dialog', { name: t(locale, 'revoke_title'), exact: true });
  await dialog.waitFor();
  await animationsDone(dialog);
  const asked = (await dialog.innerText()).includes(t(locale, 'revoke_body', { doc: 'invoice', count }));
  await dialog.getByRole('button', { name: t(locale, 'revoke_confirm'), exact: true }).click();
  const done = await page.locator('[data-sonner-toast]').filter({ hasText: t(locale, 'revoke_done', { count }) }).first()
    .waitFor({ timeout: 5000 }).then(() => true, () => false);
  await dialog.waitFor({ state: 'detached' });
  const after = await page.request.get(`${BASE}${path}`);
  const body = await after.text();
  const gone = !await menuHas(page, locale, t(locale, 'revoke'));
  report.check(danger && asked && done && after.status() === 404 && !body.includes(invoice.number) && gone,
    `${label} : « ${t(locale, 'revoke')} » en rouge après le séparateur (${count} actif${count > 1 ? 's' : ''}) après confirmation, lien coupé (${after.status()}), entrée retirée du menu`);
}

/** Devis : ordre de « Devis envoyé » et entrées WhatsApp, Copier le lien du menu. */
async function checkQuote(page, locale, label, quote) {
  await goto(page, `/quotes/${quote.id}/sent`);
  await checkOrder(page, label, 'quote');
  await goto(page, `/quotes/${quote.id}`);
  const copy = await menuHas(page, locale, t(locale, 'copy'));
  report.check(copy, `${label} : menu du devis, « ${t(locale, 'whatsapp')} » et « ${t(locale, 'copy')} »`);
}

/** Découverte : WhatsApp et Copier le lien ouvrent la carte Solo, aucun lien créé. */
async function checkLocked(page, locale, label, quote, plan, state) {
  plan.free = true;
  const posts = state.posts.length;
  try {
    await goto(page, `/quotes/${quote.id}/sent`);
    const upgrade = fmt(locale, 'settings.upgrade.title', { feature: 'quotes', plan: 'solo', kind: 'products' });
    const results = [];
    for (const [selector, gesture] of [['[data-issued-whatsapp]', 'whatsapp'], ['[data-issued-copy-link]', 'copy']]) {
      await visible(page.locator(selector)).click();
      const sheet = page.getByRole('dialog', { name: t(locale, gesture), exact: true });
      await sheet.waitFor();
      results.push((await sheet.innerText()).includes(upgrade));
      await close(page, sheet);
    }
    report.check(results.every(Boolean) && state.posts.length === posts,
      `${label} : Découverte, « WhatsApp » et « ${t(locale, 'copy')} » ouvrent « ${upgrade} », aucun lien créé`);
  } finally {
    plan.free = false;
  }
}

const browser = await launch();
try {
  for (const viewport of VIEWPORTS) {
    const { ctx, page, watch, setLocale, setTheme } = await openSession(browser, viewport);
    await ctx.grantPermissions(['clipboard-read', 'clipboard-write'], { origin: BASE });
    // WhatsApp n'est pas joint : la fenêtre ouverte reçoit une page vide.
    await ctx.route('https://wa.me/**', route => route.fulfill({ contentType: 'text/html', body: '<!doctype html><title>wa</title>' }));
    const plan = { free: false };
    await ctx.route(/\/api\/proxy\/subscriptions\/current\/?(\?.*)?$/, async route => {
      if (!plan.free) return route.continue();
      try {
        const response = await route.fetch();
        const sub = await response.json();
        await route.fulfill({ response, json: { ...sub, status: 'active', is_trial_expired: false, effective_plan_code: 'free', plan: { ...sub.plan, code: 'free' } } });
      } catch { /* Fermeture du contexte pendant une requête. */ }
    });
    const { quote, invoice } = await documentsForPlan(page);
    const state = { posts: [], replies: [], delay: 0 };
    await routeLinks(ctx, state);
    for (const locale of ['fr', 'ar']) {
      for (const theme of ['light', 'dark']) {
        if (!inMatrix(viewport, locale, theme)) continue;
        const label = `${viewport.name}px ${locale} ${theme}`;
        console.log(`\n=== ${label}`);
        await setLocale(locale);
        setTheme(theme);
        watch.setLabel(label);
        const before = watch.problems.length;
        try {
          await goto(page, `/invoices/${invoice.id}/issued`);
          await checkOrder(page, label, 'invoice');
          await checkWhatsApp(page, locale, label, invoice, state);
          await checkCopy(page, locale, label, invoice, state);
          await checkRefusals(page, locale, label, invoice, state);
          await checkRevoke(page, locale, label, invoice);
          await checkQuote(page, locale, label, quote);
          await checkLocked(page, locale, label, quote, plan, state);
        } catch (error) {
          report.check(false, `${label} : interrompu — ${error.message.split('\n')[0]}`);
        }
        const problems = watch.problems.slice(before).filter(p => !expectedNoise(p));
        report.check(problems.length === 0, `${label} : console propre, défilement jamais bloqué${problems.map(p => `\n      ${p}`).join('')}`);
      }
    }
    await ctx.close();
  }
} finally {
  await browser.close();
}
report.finish();
