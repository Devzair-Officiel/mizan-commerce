/**
 * Envoi d'une facture ou d'un devis par e-mail (lot 10b), sur la boutique d'audit (Boutique), une
 * facture émise et un devis envoyé repris ou créés (lib/documents-plan.mjs) :
 * - carte « Envois par e-mail » du détail : historique simulé (transmis, résultat incertain pour un
 *   envoi interrompu, en file) ; relu toutes les 5 s tant qu'un envoi est en file, plus ensuite ;
 *   « Renvoyer » rouvre la feuille préremplie, copie à soi décochée ;
 * - feuille ouverte depuis le menu « ⋯ » : destinataire et objet du serveur, adresse de réponse du
 *   compte, copie décochée, pied en lecture seule, envois restants ; une adresse invalide bloque l'envoi ;
 * - refus simulés : quota du jour (429 `email_quota_daily`, limite et heure de remise à zéro), limite
 *   par minute (429 sans code), puis mise en file (202) ; la même clé d'idempotence à chaque essai ;
 *   feuille rouverte : nouvelle clé, envoi déjà enregistré (409 `idempotency_key_reused`) annoncé, feuille refermée ;
 * - devis : la feuille depuis son menu ; en Découverte (formule réécrite dans `/subscriptions/current/`),
 *   « Envoyer » et le menu ouvrent la carte Solo, sans lire ni envoyer.
 * Toutes les réponses d'envoi sont simulées : aucun e-mail n'est mis en file, les quotas ne bougent pas.
 */
import { BASE, EMAIL, VIEWPORTS, createReport, inMatrix, launch, openSession } from './lib/session.mjs';
import { fmt, msg } from './lib/messages.mjs';
import { documentsForPlan } from './lib/documents-plan.mjs';
import { api } from './lib/products.mjs';
import { animationsDone } from './lib/wait.mjs';

const report = createReport();
const visible = locator => locator.filter({ visible: true });
const t = (locale, key, values) => fmt(locale, `invoices.email.${key}`, values);
const EMAILS = /\/api\/proxy\/document-emails\/(\?.*)?$/;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const RESETS_AT = new Date(Date.now() + 6 * 3600 * 1000).toISOString();
/** Texte attendu dont la date (formatée par l'interface) est inconnue : toutes ses autres parties. */
const parts = (locale, key, values) => t(locale, key, { ...values, when: '\u0000' }).split('\u0000').filter(Boolean);
/** Lecture de l'historique de la facture (relecture périodique comprise). */
const historyRead = (r, invoice) => r.method() === 'GET' && EMAILS.test(r.url()) && new URL(r.url()).searchParams.get('document_id') === invoice.id;
const expectedNoise = problem => /status of (409|429)/.test(problem) && /\/api\/proxy\/document-emails\/\)/.test(problem);

/** Envois simulés de la facture ; le premier reste en file tant que `state.queued`. */
function history(invoice, state) {
  const row = (id, status, extra) => ({
    id, status, document_kind: 'invoice', document_id: invoice.id, document_number: invoice.number, reply_to: EMAIL,
    subject: `Facture ${invoice.number}`, attempts: 1, error_code: '', created_at: new Date().toISOString(), sent_at: null, ...extra,
  });
  return [
    row('00000000-0000-4000-8000-000000000003', state.queued ? 'queued' : 'sent', { to: 'file@example.com' }),
    row('00000000-0000-4000-8000-000000000002', 'failed', { to: 'incertain@example.com', error_code: 'interrupted' }),
    row('00000000-0000-4000-8000-000000000001', 'sent', { to: 'renvoi@example.com', copy_to_self: true, subject: 'Objet repris', sent_at: new Date().toISOString() }),
  ].map(r => ({ copy_to_self: false, ...r }));
}

/** Historique de la facture et POST simulés ; le reste (devis, prepare) passe au serveur. */
async function routeEmails(ctx, invoice, state) {
  await ctx.route(EMAILS, async route => {
    const request = route.request();
    if (request.method() === 'POST') {
      state.posts.push({ key: request.headers()['idempotency-key'], body: request.postDataJSON() });
      const [status, json] = state.replies.shift() ?? [503, {}];
      return route.fulfill({ status, json });
    }
    if (new URL(request.url()).searchParams.get('document_id') !== invoice.id) return route.continue();
    return route.fulfill({ json: history(invoice, state) });
  });
}

async function goto(page, path) {
  await page.goto(`${BASE}${path}`);
  await page.waitForLoadState('networkidle');
}

/** Feuille « Envoyer par e-mail » ouverte depuis le menu « ⋯ » du détail. */
async function fromMenu(page, locale) {
  const mobile = page.viewportSize().width < 1024;
  await visible(page.getByRole('button', { name: msg(locale, 'ui.detail.more_actions'), exact: true })).click();
  await page.getByRole(mobile ? 'button' : 'menuitem', { name: t(locale, 'title'), exact: true }).click();
  return page.getByRole('dialog', { name: t(locale, 'title'), exact: true });
}

async function ready(sheet) {
  await sheet.locator('[data-email-form]').waitFor();
  await animationsDone(sheet);
}

async function close(page, sheet) {
  await page.keyboard.press('Escape');
  await sheet.waitFor({ state: 'detached' });
}

const field = (sheet, name) => sheet.locator(`[name="${name}"]`);

/** Carte : statuts (transmis, incertain, en file), relecture pendant la file puis arrêt, « Renvoyer » prérempli. */
async function checkHistory(page, locale, label, invoice, state) {
  state.queued = true;
  await goto(page, `/invoices/${invoice.id}`);
  const card = page.locator('[data-email-history]');
  await card.locator('[data-email-row]').first().waitFor();
  const rows = await card.locator('[data-email-row]').evaluateAll(items => items.map(i => i.dataset.emailRow));
  const uncertain = await card.locator('[data-email-row="uncertain"]').innerText();
  report.check(rows.join() === 'queued,uncertain,sent' && uncertain.includes(t(locale, 'history.status', { status: 'uncertain' }))
    && !uncertain.includes(t(locale, 'history.status', { status: 'failed' }))
    && await card.locator('[data-email-row="queued"] [data-email-resend]').count() === 0,
  `${label} : carte des envois, « ${t(locale, 'history.status', { status: 'uncertain' })} » pour l'envoi interrompu, pas de « Renvoyer » en file`);
  const polled = await page.waitForRequest(r => historyRead(r, invoice), { timeout: 8000 }).then(() => true, () => false);
  state.queued = false;
  await card.locator('[data-email-row="sent"]').nth(1).waitFor({ timeout: 8000 });
  // Plus rien en file : aucune relecture pendant plus d'un intervalle (5 s).
  const stopped = await page.waitForRequest(r => historyRead(r, invoice), { timeout: 6500 }).then(() => false, () => true);
  report.check(polled && stopped, `${label} : historique relu tant qu'un envoi est en file, plus ensuite`);
  await card.locator('[data-email-row="sent"]').last().locator('[data-email-resend]').click();
  const sheet = page.getByRole('dialog', { name: t(locale, 'title'), exact: true });
  await ready(sheet);
  report.check(await field(sheet, 'to').inputValue() === 'renvoi@example.com' && await field(sheet, 'subject').inputValue() === 'Objet repris'
    && !await field(sheet, 'copy_to_self').isChecked(),
  `${label} : « ${t(locale, 'history.resend')} » rouvre la feuille préremplie, copie à soi décochée`);
  await close(page, sheet);
}

/** Champs préremplis, pied en lecture seule, quotas ; une adresse invalide n'envoie rien. */
async function checkFields(page, locale, label, invoice, state) {
  const prepare = await api(page, `document-emails/prepare/?document_kind=invoice&document_id=${invoice.id}`);
  const sheet = await fromMenu(page, locale);
  await ready(sheet);
  const left = w => Math.max(w.limit - w.used, 0);
  const footer = sheet.locator('[data-email-footer]');
  report.check(await field(sheet, 'to').inputValue() === prepare.to && await field(sheet, 'subject').inputValue() === prepare.subject
    && await field(sheet, 'reply_to').inputValue() === EMAIL && await field(sheet, 'reply_to').isEditable()
    && !await field(sheet, 'copy_to_self').isChecked()
    && await footer.evaluate(el => el.tagName) === 'OUTPUT' && (await footer.innerText()).trim() === prepare.footer.trim()
    && (await sheet.locator('[data-email-quota="left"]').innerText()).trim() === t(locale, 'quota.left', { daily: left(prepare.quota.daily), monthly: left(prepare.quota.monthly) }),
  `${label} : feuille depuis « ⋯ », destinataire et objet du serveur, réponse à ${EMAIL} modifiable, copie décochée, pied en lecture seule, envois restants`);
  await field(sheet, 'to').fill('pas-une-adresse');
  await page.locator('[data-email-submit]').click();
  const blocked = await sheet.getByText(t(locale, 'email_invalid'), { exact: true }).waitFor({ timeout: 3000 }).then(() => true, () => false);
  report.check(blocked && state.posts.length === 0, `${label} : adresse invalide, « ${t(locale, 'email_invalid')} », rien d'envoyé`);
  await field(sheet, 'to').fill('client.audit@example.com');
  return sheet;
}

/** Quota du jour, limite par minute, puis mise en file : messages, même clé, feuille refermée. */
async function checkRefusals(page, locale, label, invoice, state, sheet) {
  state.replies = [
    [429, { detail: 'quota', code: 'email_quota_daily', limit: 20, resets_at: RESETS_AT }],
    [429, { detail: 'Request was throttled.' }],
    [202, { ...history(invoice, state)[0], id: '00000000-0000-4000-8000-000000000004', status: 'queued', to: 'client.audit@example.com' }],
  ];
  const submit = page.locator('[data-email-submit]');
  const refusal = sheet.locator('[data-email-refusal]');
  await submit.click();
  await refusal.waitFor();
  const daily = await refusal.innerText();
  report.check(parts(locale, 'error', { code: 'email_quota_daily', limit: 20 }).every(p => daily.includes(p)) && await sheet.isVisible(),
    `${label} : 429 email_quota_daily, « ${parts(locale, 'error', { code: 'email_quota_daily', limit: 20 })[0]}… », feuille gardée`);
  await submit.click();
  await refusal.filter({ hasText: t(locale, 'error', { code: 'throttled' }) }).waitFor({ timeout: 5000 }).catch(() => {});
  report.check(await refusal.innerText() === t(locale, 'error', { code: 'throttled' }), `${label} : 429 sans code, « ${t(locale, 'error', { code: 'throttled' })} »`);
  await submit.click();
  const queued = page.locator('[data-sonner-toast]').filter({ hasText: t(locale, 'queued') });
  const done = await queued.first().waitFor({ timeout: 5000 }).then(() => true, () => false);
  await sheet.waitFor({ state: 'detached' });
  const keys = state.posts.map(p => p.key);
  const body = state.posts.at(-1)?.body ?? {};
  report.check(done && keys.length === 3 && UUID.test(keys[0]) && keys.every(k => k === keys[0])
    && body.document_kind === 'invoice' && body.document_id === invoice.id && body.reply_to === EMAIL && body.copy_to_self === false,
  `${label} : mise en file annoncée, feuille refermée, même clé d'idempotence aux ${keys.length} essais, copie non demandée`);
}

/** Feuille rouverte : nouvelle clé ; 409 `idempotency_key_reused` annoncé (rouvrir la feuille), feuille refermée. */
async function checkReopen(page, locale, label, state) {
  const first = state.posts[0]?.key;
  state.replies = [[409, { detail: 'reused', code: 'idempotency_key_reused' }]];
  const sheet = await fromMenu(page, locale);
  await ready(sheet);
  await page.locator('[data-email-submit]').click();
  const reused = t(locale, 'error', { code: 'idempotency_key_reused' });
  const shown = await page.locator('[data-sonner-toast]').filter({ hasText: reused }).first().waitFor({ timeout: 5000 }).then(() => true, () => false);
  await sheet.waitFor({ state: 'detached' });
  const key = state.posts.at(-1)?.key;
  report.check(UUID.test(key ?? '') && key !== first, `${label} : feuille rouverte, nouvelle clé d'idempotence`);
  report.check(shown, `${label} : 409 idempotency_key_reused, « ${reused} », feuille refermée`);
}

/** Devis : la feuille depuis son menu, décrite avec son numéro. */
async function checkQuote(page, locale, label, quote) {
  await goto(page, `/quotes/${quote.id}`);
  await page.locator('[data-email-history]').waitFor();
  const sheet = await fromMenu(page, locale);
  await ready(sheet);
  report.check((await sheet.innerText()).includes(t(locale, 'description', { doc: 'quote', number: quote.number })),
    `${label} : devis ${quote.number}, carte des envois et feuille depuis « ⋯ »`);
  await close(page, sheet);
}

/** Découverte : « Envoyer » de la carte et le menu ouvrent la carte Solo ; ni lecture des quotas, ni envoi. */
async function checkLocked(page, locale, label, quote, plan) {
  const calls = [];
  const listen = r => {
    const path = new URL(r.url()).pathname;
    if (path.startsWith('/api/proxy/document-emails/') && (r.method() !== 'GET' || path.includes('/prepare'))) calls.push(`${r.method()} ${path}`);
  };
  page.on('request', listen);
  plan.free = true;
  try {
    await goto(page, `/quotes/${quote.id}`);
    const upgrade = fmt(locale, 'settings.upgrade.title', { feature: 'quotes', plan: 'solo', kind: 'products' });
    const sheet = page.getByRole('dialog', { name: t(locale, 'title'), exact: true });
    await page.locator('[data-email-new]').click();
    await sheet.waitFor();
    const card = (await sheet.innerText()).includes(upgrade) && await sheet.locator('[data-email-form]').count() === 0;
    await close(page, sheet);
    await fromMenu(page, locale);
    await sheet.waitFor();
    const menu = (await sheet.innerText()).includes(upgrade);
    await close(page, sheet);
    report.check(card && menu && calls.length === 0,
      `${label} : Découverte, « ${t(locale, 'history.send')} » et le menu ouvrent « ${upgrade} », rien de lu ni d'envoyé${calls.map(c => `\n      ${c}`).join('')}`);
  } finally {
    plan.free = false;
    page.off('request', listen);
  }
}

const browser = await launch();
try {
  for (const viewport of VIEWPORTS) {
    const { ctx, page, watch, setLocale, setTheme } = await openSession(browser, viewport);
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
    const state = { queued: false, posts: [], replies: [] };
    await routeEmails(ctx, invoice, state);
    for (const locale of ['fr', 'ar']) {
      for (const theme of ['light', 'dark']) {
        if (!inMatrix(viewport, locale, theme)) continue;
        const label = `${viewport.name}px ${locale} ${theme}`;
        console.log(`\n=== ${label}`);
        await setLocale(locale);
        setTheme(theme);
        watch.setLabel(label);
        const before = watch.problems.length;
        state.posts = [];
        try {
          await checkHistory(page, locale, label, invoice, state);
          const sheet = await checkFields(page, locale, label, invoice, state);
          await checkRefusals(page, locale, label, invoice, state, sheet);
          await checkReopen(page, locale, label, state);
          await checkQuote(page, locale, label, quote);
          await checkLocked(page, locale, label, quote, plan);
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
