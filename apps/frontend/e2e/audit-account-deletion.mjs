/**
 * Audit de « Supprimer mon compte » (Mon profil et écran « Accès suspendu »), à 1440px et 360px,
 * clair et sombre, français et arabe. La forme de la réponse est lue sur l'API réelle (propriétaire et
 * employée d'audit) ; demande et annulation sont simulées (lib/account-deletion.mjs) : aucune demande
 * enregistrée, aucun compte supprimé, aucun e-mail, aucun mot de passe refusé compté.
 */
import { BASE, PASSWORD, STAFF_EMAIL, VIEWPORTS, createReport, inMatrix, launch, openSession } from './lib/session.mjs';
import { msg } from './lib/messages.mjs';
import { nestedInteractive } from './lib/watch.mjs';
import { api } from './lib/products.mjs';
import { checkLayout } from './lib/billing.mjs';
import { isFocused, visibleButton } from './lib/form.mjs';
import { settingsGoto } from './lib/settings.mjs';
import { deletion, initial, simulateAccountDeletion } from './lib/account-deletion.mjs';

const report = createReport();
const SUPPORT = 'mailto:support@mizan-commerce.com';
const CARD = '[data-account-deletion]';
const refusal = (status, body) => ({ status, json: { detail: 'Audit', ...body } });
const shown = (locator, timeout = 8000) => locator.first().waitFor({ state: 'visible', timeout }).then(() => true, () => false);
const text = (locale) => (key) => msg(locale, `profile.deletion.${key}`);
const block = (page, name) => page.locator(`${CARD} [data-account-deletion-block=${name}]`);
const pending = (page, name) => page.locator(`${CARD} [data-account-deletion-pending=${name}]`);

/** Réponses réelles : le propriétaire est renvoyé vers sa boutique, l'employée non. */
async function checkContract(browser) {
  for (const [email, blocked] of [[undefined, 'owner_account'], [STAFF_EMAIL, null]]) {
    const { ctx, page } = await openSession(browser, VIEWPORTS[0], { email });
    const state = await api(page, 'auth/me/deletion/');
    report.check(JSON.stringify(Object.keys(state).sort()) === '["blocked","deletion","enabled"]' && typeof state.enabled === 'boolean'
      && state.blocked === blocked && state.deletion === null, `API réelle, ${blocked ? 'propriétaire' : 'employée'} : blocked=${state.blocked}`);
    await ctx.close();
  }
}

/** Raisons d'un refus : jamais de bouton, et quoi faire à la place. */
async function checkBlocked(page, state, label, locale, shot) {
  const t = text(locale);
  for (const [name, target] of [['owner_account', '/settings/data'], ['staff_account', SUPPORT], ['no_shop', SUPPORT], ['disabled', SUPPORT]]) {
    Object.assign(state, name === 'disabled' ? { enabled: false, blocked: null } : { enabled: true, blocked: name });
    await settingsGoto(page, '/profile');
    report.check(await shown(block(page, name).locator(`a[href="${target}"]`)) && await visibleButton(page, t('open')).count() === 0,
      `${label} : ${name}, renvoi vers ${target}, aucun bouton`);
    if (name === 'owner_account') {
      await checkLayout(page, report, `${label} propriétaire`, CARD);
      await shot('owner');
    }
  }
  Object.assign(state, { enabled: true, blocked: null });
}

/** Fenêtre : conséquences, mot de passe obligatoire, refus traduits, puis demande. */
async function checkRequest(page, state, label, locale, shot) {
  const t = text(locale);
  await visibleButton(page, t('open')).click();
  const dialog = page.getByRole('dialog').filter({ hasText: t('dialog_title') });
  await dialog.waitFor();
  const box = await dialog.boundingBox();
  const size = page.viewportSize();
  report.check(await isFocused(dialog.locator('h2 span')) && box.x >= 0 && box.y >= 0 && box.x + box.width <= size.width && box.y + box.height <= size.height,
    `${label} : fenêtre entière dans l'écran, focus sur le titre`);
  const effects = await dialog.locator('[data-account-deletion-effects] li').allInnerTexts();
  report.check(JSON.stringify(effects) === JSON.stringify(['access', 'zakat', 'kept', 'owner'].map((key) => t(`effects.${key}`))), `${label} : conséquences annoncées avant le mot de passe`);
  await checkLayout(page, report, `${label} fenêtre`, '[role=dialog] form > div:last-child');
  await shot('dialog');
  const submit = dialog.getByRole('button', { name: t('submit'), exact: true });
  const password = dialog.locator('input[name=password]');
  const error = (key) => shown(dialog.getByText(t(`errors.${key}`), { exact: true }));
  const before = state.requests.length;
  await submit.click();
  report.check(await error('password_required') && state.requests.length === before, `${label} : mot de passe obligatoire, aucun appel`);
  await password.fill('mauvais');
  state.refusal = refusal(400, { errors: { password: ['Audit'] } });
  await submit.click();
  report.check(await error('password_wrong') && await isFocused(password), `${label} : mot de passe refusé, sous son champ`);
  for (const [status, code, key] of [[409, 'deletion_disabled', 'disabled'], [409, 'owner_account', 'not_here'], [429, 'too_many_attempts', 'too_many_attempts'], [500, 'x', 'request_failed']]) {
    state.refusal = refusal(status, { code });
    await submit.click();
    report.check(await error(key), `${label} : refus ${status} ${code}, message traduit`);
  }
  // Demande faite dans un autre onglet : la fenêtre laisse place à l'état réel.
  state.refusal = refusal(409, { code: 'deletion_in_progress' });
  state.deletion = deletion();
  await submit.click();
  report.check(await shown(pending(page, 'scheduled')) && await page.getByRole('dialog').count() === 0, `${label} : déjà demandée ailleurs, fenêtre fermée, demande affichée`);
  Object.assign(state, { refusal: null });
  await visibleButton(page, t('cancel_cta')).click();
  report.check(await shown(page.getByText(t('cancelled'), { exact: true })) && await page.getByRole('dialog').count() === 0, `${label} : annulée, la fenêtre ne se rouvre pas`);

  await visibleButton(page, t('open')).click();
  await password.fill(PASSWORD);
  await submit.click();
  await dialog.waitFor({ state: 'hidden' });
  report.check(JSON.stringify(state.requests.at(-1)) === JSON.stringify({ password: PASSWORD }), `${label} : seul le mot de passe est envoyé, aucun compte désigné`);
  report.check(await shown(pending(page, 'scheduled')) && await visibleButton(page, t('open')).count() === 0
    && await shown(page.getByText(t('pending.hint'), { exact: true })), `${label} : demande affichée aussitôt, ce qui reste possible est dit`);
}

/** Annulation : échec, réussite interrupteur coupé, suppression commencée entre-temps. */
async function checkCancel(page, state, label, locale, shot) {
  const t = text(locale);
  const cancel = visibleButton(page, t('cancel_cta'));
  await checkLayout(page, report, `${label} demande en cours`, CARD);
  await shot('pending');
  state.cancelRefusal = refusal(503, {});
  await cancel.click();
  report.check(await shown(page.getByText(t('cancel_failed'), { exact: true })) && await cancel.isEnabled(), `${label} : annulation en échec, demande conservée`);
  Object.assign(state, { cancelRefusal: null, enabled: false });
  await cancel.click();
  report.check(await shown(page.getByText(t('cancelled'), { exact: true })) && await shown(block(page, 'disabled')), `${label} : annulée même interrupteur coupé`);
  Object.assign(state, { enabled: true, deletion: deletion({ overdue: true }), blocked: 'no_shop' });
  await settingsGoto(page, '/profile');
  report.check(await shown(pending(page, 'overdue')) && await cancel.count() === 1 && await page.getByText(t('pending.hint'), { exact: true }).count() === 0,
    `${label} : échue et retiré de l'équipe, encore annulable, propriétaire non évoqué`);
  state.blocked = 'owner_account';
  await settingsGoto(page, '/profile');
  report.check(await shown(page.getByText(t('pending.now_owner'), { exact: true })) && await cancel.count() === 1, `${label} : devenu propriétaire, prévenu que rien ne sera supprimé`);
  Object.assign(state, { blocked: null, deletion: deletion({ status: 'running' }), cancelRefusal: refusal(409, { code: 'nothing_to_cancel' }) });
  await cancel.click();
  report.check(await shown(pending(page, 'running')) && await shown(page.getByText(t('nothing_to_cancel'), { exact: true })) && await cancel.count() === 0,
    `${label} : suppression commencée entre-temps, plus d'annulation`);
  Object.assign(state, { deletion: null, cancelRefusal: null });
}

/** Membre retiré de l'équipe : son profil s'ouvre, il peut encore annuler. */
async function checkRemoved(page, state, setPalette, label, locale) {
  Object.assign(state, { deletion: deletion(), blocked: 'no_shop' });
  setPalette({ membership: null });
  await settingsGoto(page, '/profile');
  await visibleButton(page, text(locale)('cancel_cta')).click();
  report.check(await shown(block(page, 'no_shop')) && new URL(page.url()).pathname === '/profile', `${label} : compte sans boutique, profil accessible et demande annulée`);
}

/** Accès suspendu : la seule autre action est la suppression, demandée puis annulée ici. */
async function checkSuspended(page, state, label, locale, shot) {
  const t = text(locale);
  Object.assign(state, initial(), { suspended: true, unexpected: state.unexpected });
  await page.goto(`${BASE}/profile`);
  await page.waitForURL((url) => url.pathname === '/suspended');
  report.check(await shown(visibleButton(page, t('open'))), `${label} : Mon profil renvoie un membre suspendu vers « Accès suspendu », où la suppression est proposée`);
  const actions = await page.locator('main').locator('button, a').allInnerTexts();
  report.check(JSON.stringify(actions.map((a) => a.trim())) === JSON.stringify([msg(locale, 'suspended.logout'), t('open')]), `${label} : aucune autre action (${actions.join(' | ')})`);
  await checkLayout(page, report, `${label} accès suspendu`, 'main');
  await shot('suspended');
  await visibleButton(page, t('open')).click();
  const dialog = page.getByRole('dialog');
  await dialog.locator('input[name=password]').fill(PASSWORD);
  await dialog.getByRole('button', { name: t('submit'), exact: true }).click();
  report.check(await shown(pending(page, 'scheduled')) && new URL(page.url()).pathname === '/suspended', `${label} : demandée depuis l'écran suspendu`);
  await shot('suspended-pending');
  await visibleButton(page, t('cancel_cta')).click();
  report.check(await shown(page.getByText(t('cancelled'), { exact: true })), `${label} : annulée depuis l'écran suspendu`);
}

const browser = await launch();
try {
  await checkContract(browser);
  for (const viewport of VIEWPORTS) {
    const { ctx, page, watch, setLocale, setTheme, setPalette } = await openSession(browser, viewport);
    const { membership } = await api(page, 'auth/me/');
    const state = initial();
    await simulateAccountDeletion(ctx, state);
    for (const locale of ['fr', 'ar']) for (const theme of ['light', 'dark']) {
      if (!inMatrix(viewport, locale, theme)) continue;
      const label = `${viewport.name}px ${locale} ${theme === 'dark' ? 'sombre' : 'clair'}`;
      console.log(`\n=== ${label}`);
      await setLocale(locale);
      setTheme(theme);
      watch.setLabel(label);
      Object.assign(state, initial());
      setPalette({ membership: { ...membership, role: 'staff', is_admin: false } });
      const before = watch.problems.length;
      const nested = [];
      const shot = async (name) => {
        nested.push(...await nestedInteractive(page));
        await page.screenshot({ path: `results/account-deletion-${name}-${viewport.name}-${locale}-${theme}.png`, fullPage: name !== 'dialog' });
      };
      try {
        await checkBlocked(page, state, label, locale, shot);
        await settingsGoto(page, '/profile');
        await shot('open');
        await checkRequest(page, state, label, locale, shot);
        await checkCancel(page, state, label, locale, shot);
        await checkRemoved(page, state, setPalette, label, locale);
        await checkSuspended(page, state, label, locale, shot);
      } catch (error) {
        report.check(false, `${label} : parcours interrompu — ${error.message.split('\n')[0]}`);
      }
      report.check(state.unexpected.length === 0, `${label} : aucun appel de suppression non prévu ${state.unexpected.join(' ')}`);
      // Seules erreurs attendues : les refus simulés ci-dessus.
      const issues = watch.problems.slice(before).filter((p) => !(/status of (400|409|429|500|503)/.test(p) && p.includes('/auth/me/deletion'))
        && !(/status of 403/.test(p) && /\/auth\/me/.test(p)));
      const problems = [...issues, ...nested.map((n) => `imbriqué : ${n}`)];
      report.check(problems.length === 0, `${label} : console propre, aucun élément imbriqué${problems.map((p) => `\n      ${p}`).join('')}`);
    }
    await ctx.close();
  }
} finally {
  await browser.close();
}
report.finish();
