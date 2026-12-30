/**
 * Audit de « Supprimer ma boutique » (Paramètres › Données et confidentialité), à 1440px et 360px,
 * clair et sombre, français et arabe. L'API est simulée (lib/shop-deletion.mjs) : aucune demande
 * enregistrée, aucune boutique supprimée, aucun e-mail, aucun mot de passe refusé compté.
 * Interrupteur coupé et abonnement en cours, demande (export proposé, renonciation, refus), bandeau
 * de tous les membres, restrictions, annulation, y compris abonnement déjà arrêté.
 */
import { BASE, PASSWORD, VIEWPORTS, createReport, inMatrix, launch, openSession } from './lib/session.mjs';
import { msg } from './lib/messages.mjs';
import { nestedInteractive } from './lib/watch.mjs';
import { api } from './lib/products.mjs';
import { checkLayout } from './lib/billing.mjs';
import { isFocused, visibleButton } from './lib/form.mjs';
import { settingsGoto, settingsOverflow } from './lib/settings.mjs';
import { PAID_UNTIL, deletion, initial, simulateDeletion } from './lib/shop-deletion.mjs';

const report = createReport();
const PAGE = '/settings/data';
const SUPPORT = 'mailto:support@mizan-commerce.com';
const BANNER = '[data-deletion-banner]';
const refusal = (status, body) => ({ status, json: { detail: 'Audit', ...body } });
const shown = (locator, timeout = 8000) => locator.first().waitFor({ state: 'visible', timeout }).then(() => true, () => false);
/** Texte d'un message avant sa première valeur. */
const head = (locale, key) => msg(locale, key).split('{')[0].trim();

/** Interrupteur coupé : support@ ; abonnement en cours : lien vers Abonnement ; jamais de bouton. */
async function checkBlocked(page, state, label, locale) {
  const t = (key) => msg(locale, `settings.data.deletion.${key}`);
  state.enabled = false;
  await settingsGoto(page, PAGE);
  const block = (name) => page.locator(`[data-deletion-block=${name}]`);
  report.check(await shown(block('disabled').locator(`a[href="${SUPPORT}"]`)) && await visibleButton(page, t('open')).count() === 0,
    `${label} : interrupteur coupé, renvoi vers support@, aucun bouton`);
  Object.assign(state, { enabled: true, subscription: { blocked: true, paid_until: null } });
  await settingsGoto(page, PAGE);
  report.check(await shown(block('subscription').locator('a[href="/settings/subscription"]')) && await visibleButton(page, t('open')).count() === 0,
    `${label} : abonnement en cours, renvoi vers Abonnement, aucun bouton`);
}

/** Fenêtre : focus, export proposé avant, renonciation obligatoire, champs et refus traduits. */
async function checkRequest(page, state, label, locale, shot) {
  const t = (key) => msg(locale, `settings.data.deletion.${key}`);
  state.subscription = { blocked: false, paid_until: PAID_UNTIL };
  await settingsGoto(page, PAGE);
  await visibleButton(page, t('open')).click();
  const dialog = page.getByRole('dialog').filter({ hasText: t('dialog_title') });
  await dialog.waitFor();
  const box = await dialog.boundingBox();
  const size = page.viewportSize();
  report.check(await isFocused(dialog.locator('h2 span')) && box.x >= 0 && box.y >= 0 && box.x + box.width <= size.width && box.y + box.height <= size.height,
    `${label} : fenêtre entière dans l'écran, focus sur le titre`);
  await dialog.locator('[data-deletion-export=missing]').getByRole('button').click();
  const exporting = page.getByRole('dialog').filter({ hasText: msg(locale, 'settings.data.export.dialog_title') });
  report.check(await shown(exporting) && await page.getByRole('dialog').count() === 1, `${label} : export proposé avant, sa fenêtre remplace celle de la suppression`);
  await exporting.getByRole('button', { name: msg(locale, 'settings.data.export.cancel'), exact: true }).click();
  await exporting.waitFor({ state: 'hidden' });

  await visibleButton(page, t('open')).click();
  await dialog.waitFor();
  await checkLayout(page, report, `${label} fenêtre`, '[data-deletion-export], [data-deletion-waiver], [role=dialog] form > div:last-child');
  const cut = await dialog.evaluate((el) => {
    const frame = el.getBoundingClientRect();
    return [...el.querySelectorAll('button, input, p')].filter((child) => {
      const { left, right, width } = child.getBoundingClientRect();
      return width > 1 && (left < frame.left || right > frame.right);
    }).map((child) => child.textContent || child.name);
  });
  report.check(cut.length === 0, `${label} : rien de coupé au bord de la fenêtre ${cut.join(' | ')}`);
  await shot('dialog');
  const submit = dialog.getByRole('button', { name: t('submit'), exact: true });
  const name = dialog.locator('input[name=shop_name]');
  const password = dialog.locator('input[name=password]');
  const waiver = dialog.locator('input[name=waiver]');
  const error = (key) => shown(dialog.getByText(t(`errors.${key}`), { exact: true }));
  await submit.click();
  report.check(await error('shop_name_required') && await error('password_required') && state.requests.length === 0, `${label} : nom et mot de passe obligatoires, aucun appel`);
  await name.fill('mauvais nom');
  await password.fill('mauvais');
  await submit.click();
  report.check(await error('waiver_required') && state.requests.length === 0, `${label} : renonciation obligatoire, aucun appel`);
  await waiver.check();
  state.refusal = refusal(400, { errors: { shop_name: ['Audit'], password: ['Audit'] } });
  await submit.click();
  report.check(await error('shop_name_wrong') && await error('password_wrong') && await isFocused(name), `${label} : nom et mot de passe refusés, sous leur champ`);
  for (const [status, code, key] of [[409, 'shop_busy', 'shop_busy'], [409, 'deletion_disabled', 'disabled'], [429, 'too_many_attempts', 'too_many_attempts'], [503, 'payment_unavailable', 'unavailable']]) {
    state.refusal = refusal(status, { code });
    await submit.click();
    report.check(await error(key), `${label} : refus ${status} ${code}, message traduit`);
  }
  const later = new Date(Date.parse(PAID_UNTIL) + 30 * 86_400_000).toISOString();
  state.subscription = { blocked: false, paid_until: later };
  state.refusal = refusal(409, { code: 'waiver_required', paid_until: later });
  await submit.click();
  report.check(await error('waiver_changed') && !(await waiver.isChecked()), `${label} : date d'abonnement changée, l'accord est à redonner`);
  state.refusal = null;
  await waiver.check();
  await name.fill('Boutique audit');
  await password.fill(PASSWORD);
  await submit.click();
  await dialog.waitFor({ state: 'hidden' });
  report.check(JSON.stringify(state.requests.at(-1)) === JSON.stringify({ shop_name: 'Boutique audit', password: PASSWORD, waived_until: later }),
    `${label} : nom, mot de passe et date affichée envoyés, rien d'autre`);
  report.check(await shown(page.locator(`${BANNER}[data-deletion-banner=scheduled]`)) && await shown(page.locator('[data-deletion-block=pending]'))
    && await visibleButton(page, t('open')).count() === 0, `${label} : bandeau affiché aussitôt, plus de seconde demande possible`);
}

/** Pendant le délai : bandeau unique, Abonnement et Équipe sans les actions suspendues. */
async function checkSuspended(page, state, label, locale, shot) {
  await page.goto(`${BASE}/dashboard`);
  state.mode = 'past_due';
  await settingsGoto(page, '/dashboard');
  report.check(await shown(page.locator(BANNER)) && await page.locator('[data-billing-banner]').count() === 0, `${label} : un seul bandeau, même avec un paiement en retard`);
  await checkLayout(page, report, `${label} bandeau`, BANNER);
  Object.assign(state, { mode: 'monthly', cancelAtEnd: true });
  await settingsGoto(page, '/settings/subscription');
  await page.locator('[data-current-plan]').waitFor();
  const enabled = await page.locator('[data-plan-lock] ~ div button:enabled').evaluateAll((els) => els.filter((el) => !el.closest('[role=tablist]')).map((el) => el.textContent.trim()));
  report.check(await page.locator('[data-plan-lock=lock_deletion]').count() === 1 && enabled.length === 0
    && await page.locator('[data-current-plan] button').count() === 0, `${label} : Abonnement, ni reprise, ni portail, ni changement ${enabled.join(' | ')}`);
  await shot('subscription');
  await settingsGoto(page, '/settings/team');
  const add = visibleButton(page, msg(locale, 'team.add_member'));
  report.check(await add.isDisabled() && await shown(page.locator('#team-suspended')), `${label} : Équipe, ajout de membre inactif et expliqué`);
  await shot('team');
}

/** Admin et employé voient le bandeau, sans pouvoir annuler. */
async function checkMembers(page, setPalette, label, locale) {
  const { membership } = await api(page, 'auth/me/');
  for (const role of ['admin', 'staff']) {
    setPalette({ membership: { ...membership, role, is_admin: role === 'admin' } });
    await settingsGoto(page, '/dashboard');
    report.check(await shown(page.locator(BANNER).getByText(msg(locale, 'layout.deletion.owner_cancels'), { exact: true }))
      && await page.locator(`${BANNER} button`).count() === 0, `${label} : ${role}, bandeau sans annulation`);
  }
  setPalette({});
}

/** Annulation : échec, réussite simple, demande déjà partie, puis abonnement déjà arrêté. */
async function checkCancel(page, state, label, locale, shot) {
  const t = (key) => msg(locale, `layout.deletion.${key}`);
  const cancel = page.locator(BANNER).getByRole('button', { name: t('cancel_cta'), exact: true });
  await settingsGoto(page, PAGE);
  await shot('pending');
  state.cancelRefusal = refusal(503, {});
  await cancel.click();
  report.check(await shown(page.locator(BANNER).getByText(t('cancel_failed'), { exact: true })), `${label} : annulation en échec, bandeau conservé`);
  state.cancelRefusal = null;
  state.enabled = false;
  await cancel.click();
  report.check(await shown(page.getByText(t('cancelled'), { exact: true })) && await page.locator(BANNER).count() === 0,
    `${label} : annulée même interrupteur coupé, bandeau retiré`);

  state.deletion = deletion({ overdue: true, subscription_stopped: true });
  await settingsGoto(page, '/dashboard');
  report.check(await shown(page.locator(BANNER).getByText(t('subscription_stopped'), { exact: true }))
    && (await page.locator(BANNER).innerText()).includes(head(locale, 'layout.deletion.overdue')), `${label} : échue et abonnement arrêté, annoncé avant l'annulation`);
  await shot('stopped-banner');
  await cancel.click();
  const dialog = page.getByRole('dialog').filter({ hasText: t('stopped.subscription') });
  report.check(await shown(dialog) && await dialog.locator(`a[href="${SUPPORT}"]`).count() === 1
    && await dialog.locator('a[href="/settings/subscription"]').count() === 1, `${label} : abonnement déjà arrêté, fenêtre avec support@ et formules`);
  await shot('stopped-dialog');
  await dialog.getByRole('button', { name: t('stopped.close'), exact: true }).click();
  await dialog.waitFor({ state: 'hidden' });

  state.deletion = deletion();
  await settingsGoto(page, '/dashboard');
  state.cancelRefusal = refusal(409, { code: 'nothing_to_cancel' });
  state.deletion = deletion({ status: 'running' });
  await cancel.click();
  report.check(await shown(page.getByText(t('nothing_to_cancel'), { exact: true })) && await shown(page.locator('[data-deletion-banner=running]'))
    && await cancel.count() === 0, `${label} : suppression commencée entre-temps, plus d'annulation`);
}

/** Demande créée ailleurs pendant la saisie d'un membre : refus du serveur traduit. */
async function checkRace(page, state, label, locale) {
  Object.assign(state, { deletion: null, cancelRefusal: null, cancelAtEnd: false });
  await settingsGoto(page, '/settings/team');
  await visibleButton(page, msg(locale, 'team.add_member')).click();
  const dialog = page.getByRole('dialog');
  await dialog.locator('input[name=email]').fill('audit-refus@example.com');
  await dialog.locator('input[name=full_name]').fill('Audit');
  await dialog.locator('input[name=password]').fill(PASSWORD);
  await dialog.locator('button[type=submit]').click();
  report.check(await shown(dialog.getByText(msg(locale, 'team.errors.deletion_pending'), { exact: true })) && state.members === 1,
    `${label} : ajout refusé par le serveur, message traduit`);
}

/** Demande faite dans un autre onglet : la fenêtre se ferme, et ne se rouvre pas après l'annulation. */
async function checkElsewhere(page, state, label, locale) {
  const t = (key) => msg(locale, `settings.data.deletion.${key}`);
  Object.assign(state, { enabled: true, deletion: null, cancelRefusal: null, subscription: { blocked: false, paid_until: null } });
  await settingsGoto(page, PAGE);
  await visibleButton(page, t('open')).click();
  const dialog = page.getByRole('dialog').filter({ hasText: t('dialog_title') });
  await dialog.locator('input[name=shop_name]').fill('Boutique audit');
  await dialog.locator('input[name=password]').fill(PASSWORD);
  state.refusal = refusal(409, { code: 'deletion_in_progress' });
  state.deletion = deletion();
  await dialog.getByRole('button', { name: t('submit'), exact: true }).click();
  report.check(await shown(page.locator('[data-deletion-block=pending]')) && await page.getByRole('dialog').count() === 0,
    `${label} : déjà demandée ailleurs, fenêtre fermée, demande affichée`);
  state.refusal = null;
  await page.locator(BANNER).getByRole('button', { name: msg(locale, 'layout.deletion.cancel_cta'), exact: true }).click();
  await page.locator('[data-deletion-block=pending]').waitFor({ state: 'detached' });
  report.check(!(await shown(dialog, 1000)) && await shown(visibleButton(page, t('open'))), `${label} : annulée, la fenêtre ne se rouvre pas`);
}

const browser = await launch();
try {
  for (const viewport of VIEWPORTS) {
    const { ctx, page, watch, setLocale, setTheme, setPalette } = await openSession(browser, viewport);
    const state = initial();
    await simulateDeletion(ctx, state);
    for (const locale of ['fr', 'ar']) for (const theme of ['light', 'dark']) {
      if (!inMatrix(viewport, locale, theme)) continue;
      const label = `${viewport.name}px ${locale} ${theme === 'dark' ? 'sombre' : 'clair'}`;
      console.log(`\n=== ${label}`);
      await setLocale(locale);
      setTheme(theme);
      watch.setLabel(label);
      Object.assign(state, initial());
      const before = watch.problems.length;
      const nested = [];
      const shot = async (name) => {
        nested.push(...await nestedInteractive(page));
        await page.screenshot({ path: `results/shop-deletion-${name}-${viewport.name}-${locale}-${theme}.png`, fullPage: !name.includes('dialog') });
      };
      try {
        await checkBlocked(page, state, label, locale);
        const overflow = await settingsOverflow(page);
        report.check(!overflow.document && overflow.elements.length === 0, `${label} : aucun débordement ${overflow.elements.join(' ; ')}`);
        await checkRequest(page, state, label, locale, shot);
        await checkSuspended(page, state, label, locale, shot);
        await checkMembers(page, setPalette, label, locale);
        await checkCancel(page, state, label, locale, shot);
        await checkRace(page, state, label, locale);
        await checkElsewhere(page, state, label, locale);
      } catch (error) {
        report.check(false, `${label} : parcours interrompu — ${error.message.split('\n')[0]}`);
      } finally {
        setPalette({});
      }
      report.check(state.unexpected.length === 0 && state.posts.length === 0, `${label} : aucun appel non prévu ${[...state.unexpected, ...state.posts].join(' ')}`);
      // Seules erreurs attendues : les refus simulés ci-dessus.
      const issues = watch.problems.slice(before).filter((p) => !(/status of (400|409|429|503)/.test(p) && /\/shop\/(deletion|members)/.test(p)));
      const problems = [...issues, ...nested.map((n) => `imbriqué : ${n}`)];
      report.check(problems.length === 0, `${label} : console propre, aucun élément imbriqué${problems.map((p) => `\n      ${p}`).join('')}`);
    }
    await ctx.close();
  }
} finally {
  await browser.close();
}
report.finish();
