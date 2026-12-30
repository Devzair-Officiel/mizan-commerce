/**
 * Audit de « Télécharger mes données » (Paramètres › Données et confidentialité), à 1440px et 360px, clair et
 * sombre, français et arabe. L'API est simulée : aucun export préparé, aucun e-mail envoyé, aucun
 * mot de passe refusé compté sur le compte d'audit. Demande (erreurs 400, 409, 429, 503), suivi
 * relu sans recharger la page, archive prête, incomplète, expirée ou en échec, téléchargement par
 * un lien demandé au clic, puis administrateur non propriétaire : ni entrée de menu, ni appel.
 */
import { BASE, PASSWORD, VIEWPORTS, createReport, inMatrix, launch, openSession } from './lib/session.mjs';
import { fmt, msg } from './lib/messages.mjs';
import { nestedInteractive } from './lib/watch.mjs';
import { api } from './lib/products.mjs';
import { isFocused, visibleButton } from './lib/form.mjs';
import { settingsGoto, settingsOverflow } from './lib/settings.mjs';

const report = createReport();
const ID = '00000000-0000-4000-8000-000000000001';
const EXPORTS = /\/api\/proxy\/shop\/data-exports\/?$/;
const DOWNLOAD = /\/api\/proxy\/shop\/data-exports\/[0-9a-f-]{36}\/download\/?$/;
const ARCHIVE = 'https://bucket.audit.invalid/exports/archive.zip';
const HOUR = 3_600_000;
const shown = (locator, timeout = 8000) => locator.first().waitFor({ state: 'visible', timeout }).then(() => true, () => false);

function dataRequest(status, extra = {}) {
  const now = Date.now();
  const done = status === 'pending' || status === 'running' ? null : new Date(now).toISOString();
  return {
    id: ID, status, error_code: '', created_at: new Date(now - HOUR).toISOString(), finished_at: done,
    expires_at: status === 'completed' ? new Date(now + 48 * HOUR).toISOString() : null,
    size_bytes: status === 'completed' ? 12_345_678 : 0, file_count: 0, missing_files: 0, ...extra,
  };
}

/** Serveur simulé : `state.request` est la dernière demande, `state.refusal` la réponse du prochain POST. */
async function simulate(ctx) {
  const state = { request: null, refusal: null, gone: false, reads: 0, posts: [], downloads: 0 };
  await ctx.route(EXPORTS, (route) => {
    if (route.request().method() === 'GET') {
      state.reads += 1;
      return route.fulfill({ json: { request: state.request } });
    }
    state.posts.push(route.request().postDataJSON());
    if (state.refusal) return route.fulfill(state.refusal);
    state.request = dataRequest('pending');
    return route.fulfill({ status: 202, json: { request: state.request } });
  });
  await ctx.route(DOWNLOAD, (route) => {
    state.downloads += 1;
    return state.gone ? route.fulfill({ status: 404, json: { detail: 'Audit' } }) : route.fulfill({ json: { url: ARCHIVE } });
  });
  await ctx.route(ARCHIVE, (route) => route.fulfill({
    contentType: 'application/zip', headers: { 'Content-Disposition': 'attachment; filename="mizan-export-audit.zip"' }, body: 'PK',
  }));
  return state;
}

/** Fenêtre de demande : focus, taille, erreurs traduites, puis demande acceptée. */
async function checkDialog(page, state, label, locale) {
  const t = (key) => msg(locale, `settings.data.export.${key}`);
  await visibleButton(page, t('request')).click();
  const dialog = page.getByRole('dialog').filter({ hasText: t('dialog_title') });
  await dialog.waitFor();
  const input = dialog.locator('input[name=password]');
  const submit = dialog.getByRole('button', { name: t('submit'), exact: true });
  const box = await dialog.boundingBox();
  const size = page.viewportSize();
  report.check(await isFocused(input) && box.x >= 0 && box.y >= 0 && box.x + box.width <= size.width && box.y + box.height <= size.height,
    `${label} : fenêtre entière dans l'écran, focus sur le mot de passe`);
  report.check(await dialog.locator('[data-export-replaces]').count() === 0, `${label} : aucune archive à remplacer, rien d'annoncé`);
  const heights = await dialog.locator('form button[type=submit], form input').evaluateAll((els) => els.map((el) => el.getBoundingClientRect().height));
  report.check(heights.every((h) => h >= 43.5), `${label} : champ et bouton d'au moins 44 px (${heights.join(', ')})`);
  await submit.click();
  report.check(await shown(dialog.getByText(t('password_required'), { exact: true })) && state.posts.length === 0, `${label} : mot de passe obligatoire, aucun appel`);
  await input.fill('mauvais');
  state.refusal = { status: 400, json: { detail: 'Audit', errors: { password: ['Audit'] } } };
  await submit.click();
  report.check(await shown(dialog.getByText(t('password_wrong'), { exact: true })) && await isFocused(input)
    && await input.getAttribute('aria-invalid') === 'true', `${label} : mot de passe incorrect, sous le champ, focus rendu`);
  for (const [status, key] of [[409, 'in_progress'], [429, 'too_many_attempts'], [503, 'unavailable']]) {
    state.refusal = { status, json: { detail: 'Audit' } };
    await submit.click();
    report.check(await shown(dialog.getByRole('alert').getByText(t(key), { exact: true })), `${label} : refus ${status}, message traduit`);
  }
  state.refusal = null;
  await input.fill(PASSWORD);
  await submit.click();
  await dialog.waitFor({ state: 'hidden' });
  report.check(JSON.stringify(state.posts.at(-1)) === JSON.stringify({ password: PASSWORD }), `${label} : seul le mot de passe est envoyé`);
}

/** Préparation suivie sans recharger, archive prête et incomplète, téléchargement, remplacement. */
async function checkFollowUp(page, state, label, locale) {
  const t = (key) => msg(locale, `settings.data.export.${key}`);
  const card = (status) => page.locator(`[data-export-status=${status}]`);
  report.check(await shown(card('pending').getByText(t('status.preparing'), { exact: true }))
    && await visibleButton(page, t('request_again')).count() === 0, `${label} : en préparation, pas de seconde demande possible`);
  state.request = dataRequest('completed', { missing_files: 2 });
  report.check(await shown(card('completed'), 9000), `${label} : « prête » apparaît sans recharger la page`);
  report.check((await card('completed').innerText()).includes(fmt(locale, 'settings.data.export.missing_files', { count: 2 })), `${label} : deux fichiers manquants signalés`);
  const reads = state.reads;
  await page.waitForTimeout(6000);
  report.check(state.reads === reads, `${label} : relecture arrêtée une fois l'archive prête`);
  report.check(state.downloads === 0 && !(await page.content()).includes(ARCHIVE), `${label} : aucun lien demandé avant le clic`);
  const [download] = await Promise.all([page.waitForEvent('download', { timeout: 8000 }), visibleButton(page, t('download')).click()]);
  report.check(download.suggestedFilename() === 'mizan-export-audit.zip' && state.downloads === 1
    && new URL(page.url()).pathname === '/settings/data', `${label} : archive téléchargée par le lien demandé au clic, page conservée`);
  await visibleButton(page, t('request_again')).click();
  report.check(await shown(page.locator('[data-export-replaces]')), `${label} : remplacement de l'archive annoncé`);
  await page.getByRole('dialog').getByRole('button', { name: t('cancel'), exact: true }).click();
  await page.getByRole('dialog').waitFor({ state: 'hidden' });
  state.gone = true;
  state.request = dataRequest('expired');
  await visibleButton(page, t('download')).click();
  report.check(await shown(page.getByText(t('download_failed'), { exact: true })) && await shown(card('expired'))
    && await visibleButton(page, t('download')).count() === 0, `${label} : archive expirée au clic, état relu, bouton retiré`);
  state.request = dataRequest('failed', { error_code: 'timeout' });
  await settingsGoto(page, '/settings/data');
  report.check(await shown(card('failed').getByText(t('status.failed'), { exact: true })) && await visibleButton(page, t('request_again')).isEnabled(),
    `${label} : échec expliqué, nouvelle demande possible`);
}

/** Administrateur : l'entrée disparaît, l'adresse affiche un message, l'API n'est pas appelée. */
async function checkAdmin(page, state, setPalette, label, locale) {
  const { membership } = await api(page, 'auth/me/');
  setPalette({ membership: { ...membership, role: 'admin', is_admin: true } });
  const reads = state.reads;
  await settingsGoto(page, '/settings/data');
  report.check(await shown(page.getByText(msg(locale, 'settings.data.owner_only'), { exact: true })) && state.reads === reads,
    `${label} : administrateur, page réservée au propriétaire, aucun appel`);
  await settingsGoto(page, '/settings');
  report.check(await page.locator('a[href="/settings/subscription"]').count() > 0 && await page.locator('a[href="/settings/data"]').count() === 0,
    `${label} : administrateur, « Données et confidentialité » absente des réglages`);
  setPalette({});
}

const browser = await launch();
try {
  for (const viewport of VIEWPORTS) {
    const { ctx, page, watch, setLocale, setTheme, setPalette } = await openSession(browser, viewport);
    for (const locale of ['fr', 'ar']) for (const theme of ['light', 'dark']) {
      if (!inMatrix(viewport, locale, theme)) continue;
      const label = `${viewport.name}px ${locale} ${theme === 'dark' ? 'sombre' : 'clair'}`;
      console.log(`\n=== ${label}`);
      await setLocale(locale);
      setTheme(theme);
      watch.setLabel(label);
      const before = watch.problems.length;
      const nested = [];
      const shot = (name) => page.screenshot({ path: `results/data-export-${name}-${viewport.name}-${locale}-${theme}.png`, fullPage: true });
      const state = await simulate(ctx);
      try {
        await settingsGoto(page, '/settings');
        await page.locator('a[href="/settings/data"]').filter({ visible: true }).click();
        await page.waitForURL(`${BASE}/settings/data`);
        await checkDialog(page, state, label, locale);
        await checkFollowUp(page, state, label, locale);
        state.gone = false;
        state.request = dataRequest('completed', { missing_files: 1 });
        await settingsGoto(page, '/settings/data');
        await page.locator('[data-export-status=completed]').waitFor();
        const overflow = await settingsOverflow(page);
        report.check(!overflow.document && overflow.elements.length === 0, `${label} : aucun débordement ${overflow.elements.join(' ; ')}`);
        nested.push(...await nestedInteractive(page));
        await shot('ready');
        await visibleButton(page, msg(locale, 'settings.data.export.request_again')).click();
        await page.locator('[data-export-replaces]').waitFor();
        nested.push(...await nestedInteractive(page));
        await shot('dialog');
        await checkAdmin(page, state, setPalette, label, locale);
      } catch (error) {
        report.check(false, `${label} : parcours interrompu — ${error.message.split('\n')[0]}`);
      } finally {
        setPalette({});
        for (const route of [EXPORTS, DOWNLOAD, ARCHIVE]) await ctx.unroute(route);
      }
      // Seules erreurs attendues : les refus simulés ci-dessus.
      const issues = watch.problems.slice(before).filter((p) => !(/status of (400|404|409|429|503)/.test(p) && p.includes('/data-exports')));
      const problems = [...issues, ...nested.map((n) => `imbriqué : ${n}`)];
      report.check(problems.length === 0, `${label} : console propre, aucun élément imbriqué${problems.map((p) => `\n      ${p}`).join('')}`);
    }
    await ctx.close();
  }
} finally {
  await browser.close();
}
report.finish();
