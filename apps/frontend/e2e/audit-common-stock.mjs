/**
 * Audit d'un article en stock commun dans le formulaire article, à 1440px et 360px, en clair et en
 * sombre, en français et en arabe (tableau sur desktop, cartes empilées sur mobile) :
 * - choix du stock : dès deux formats, en pièces comme en kg (« par format » coché, formulaire inchangé :
 *   pas de colonne Contenu), légende, aide et exemple de chaque choix dans l'unité de l'article (pièce,
 *   puis kg) ; en pièces, « Un stock commun » donne l'aide de la carte en pièces et « 5,00 € la pièce »
 *   pour un lot de 6 à 30 € ; « Un stock commun » ajoute Contenu (focus) et la carte « Stock commun »
 *   (aide en kg), les lignes perdent stock, prix d'achat et seuil ;
 * - création de 3 seaux de 4, 7 et 23 kg à 50, 80 et 230 €, 100 kg en stock, achat 6,50 €/kg : marge
 *   de 35 à 48 %, « Pour chaque format », prix par kg de chaque format (« 12,50 € par kg », 11,43,
 *   10,00) et estimation (25, 14, 4) ;
 *   « Prix de vente estimé par kg, pour la zakât » et son aide ; seau 4 kg à 90 € : « Utiliser » recopie
 *   22.50 (cible de 44 px) ; « Comment l'estimer ? » ouvre la fiche au clavier, Échap rend le focus ;
 *   prix de vente estimé obligatoire ; stock commun et formats relus dans l'API et sur la fiche ;
 * - modification : stock actuel (100 kg) en lecture seule avec le lien d'entrée de stock, plus de
 *   question, contenus en lecture seule ; un 4e format ajouté puise dans le stock commun ;
 * - article en stock commun à un seul format qui puise (créé par l'API) : en modification, pas de
 *   « Revenir à un format unique » (il enverrait ce format comme un format à stock propre).
 * Captures (création, fiche, modification) dans `results/common-stock-*.png`.
 * Nettoyage : les articles (ils ont du stock) sont désactivés.
 */
import { BASE, VIEWPORTS, createReport, inMatrix, launch, openSession } from './lib/session.mjs';
import { fmt, msg } from './lib/messages.mjs';
import { api, deactivate } from './lib/products.mjs';
import { checkEstimateSheet } from './lib/basis.mjs';
import { textbox, visibleButton } from './lib/form.mjs';
import { nestedInteractive } from './lib/watch.mjs';

const report = createReport();
const BUCKETS = [
  { name: 'Seau 4 kg', content: '4', price: '50', perKg: '12[.,]50', count: 25 },
  { name: 'Seau 7 kg', content: '7', price: '80', perKg: '11[.,]43', count: 14 },
  { name: 'Seau 23 kg', content: '23', price: '230', perKg: '10[.,]00', count: 4 },
];

async function goto(page, path, nested) {
  await page.goto(`${BASE}${path}`);
  await page.waitForLoadState('networkidle');
  nested.push(...await nestedInteractive(page));
}

const fields = (page, f, key, values) => textbox(page, f(key, values)).filter({ visible: true });
const shot = (page, ctx, step) => page.screenshot({ path: `results/common-stock-${step}-${ctx.viewport.name}-${ctx.locale}-${ctx.theme}.png`, fullPage: true });
const isChecked = (radio) => radio.isChecked().catch(() => false);
const shown = (page, text) => page.getByText(text, { exact: true }).filter({ visible: true }).count().then((n) => n > 0);
/** Texte d'un prix par unité (« {price} par kg ») : ce qui l'entoure, sans le prix. */
const priceWords = (f, unit) => f('common_hint_price', { unit, price: '\u0000' }).split('\u0000').map((part) => part.trim()).filter(Boolean);

/** Légende, aide et exemple de chaque choix, dans l'unité `unit` (textes fixes : aucun calcul sur la saisie). */
async function choiceTexts(page, f, unit) {
  const keys = ['stock_mode_legend', 'stock_mode_own_help', 'stock_mode_own_example', 'stock_mode_pool_help', 'stock_mode_pool_example'];
  return (await Promise.all(keys.map((key) => shown(page, f(key, { unit }))))).every(Boolean);
}

/** En pièces, « Un stock commun » : aide de la carte en pièces, lot de 6 à 30 € → « 5,00 € la pièce » ; retour au stock par format. */
async function commonInPieces(page, f, own, pool) {
  await page.locator('label').filter({ has: pool }).click();
  await fields(page, f, 'content').first().fill('6');
  await fields(page, f, 'selling_price').first().fill('30');
  const hint = page.locator('li').filter({ visible: true }).filter({ hasText: /5[.,]00/ }).last();
  const text = await hint.innerText().catch(() => '');
  const state = {
    help: await shown(page, f('common_help', { unit: 'piece' })),
    title: await shown(page, f('common_hints_title')),
    perPiece: priceWords(f, 'piece').every((part) => text.includes(part)),
  };
  await fields(page, f, 'selling_price').first().fill('');
  await page.locator('label').filter({ has: own }).click();
  return state;
}

/** Deux formats en pièces : le choix est affiché (par format pré-choisi, pas de Contenu) ; en kg il reste. */
async function askQuestion(page, t, ctx) {
  const f = (key, values) => fmt(ctx.locale, `articles.form.${key}`, values);
  const own = page.getByRole('radio', { name: f('stock_mode_own') });
  const pool = page.getByRole('radio', { name: f('stock_mode_pool') });
  await visibleButton(page, f('formats_multiple')).click();
  await pool.waitFor({ timeout: 4000 }).catch(() => {});
  const pieces = { poolShown: await pool.count() === 1, ownChecked: await isChecked(own), noContent: await fields(page, f, 'content').count() === 0,
    ownColumns: await fields(page, f, 'initial_stock').count() === 2, piecesTexts: await choiceTexts(page, f, 'piece') };
  const common = await commonInPieces(page, f, own, pool);
  await page.getByRole('combobox', { name: t('articles.form.unit') }).click();
  await page.getByRole('option', { name: t('articles.units.kilogram'), exact: true }).click();
  const kg = { kept: await pool.count() === 1, ownStill: await isChecked(own), kgTexts: await choiceTexts(page, f, 'kg') };
  const state = { ...pieces, ...kg };
  report.check(Object.values(state).every(Boolean),
    `${ctx.label} : 2 formats en pièces → choix du stock affiché (« ${f('stock_mode_legend')} »), « ${f('stock_mode_own')} » coché, sans Contenu, exemples en pièces ; en kg il reste, exemples en kg (« ${f('stock_mode_pool_example', { unit: 'kg' })} ») ${JSON.stringify(state)}`);
  report.check(Object.values(common).every(Boolean),
    `${ctx.label} : en pièces, « ${f('stock_mode_pool')} » → « ${f('common_help', { unit: 'piece' })} », lot de 6 à 30 € → « ${f('common_hint_price', { unit: 'piece', price: '5,00 €' })} » ${JSON.stringify(common)}`);
  return pool;
}

/** « Un stock commun » : Contenu (focus), carte « Stock commun », lignes sans stock, prix d'achat ni seuil. */
async function chooseCommon(page, t, ctx, pool) {
  const f = (key, values) => fmt(ctx.locale, `articles.form.${key}`, values);
  await page.locator('label').filter({ has: pool }).click();
  const contents = fields(page, f, 'content');
  await contents.first().waitFor();
  const state = {
    checked: await isChecked(pool),
    focus: await contents.first().evaluate((el) => el === document.activeElement),
    rows: await contents.count() === 2,
    section: await shown(page, f('common_section')) && await shown(page, f('common_help', { unit: 'kg' })),
    noRowStock: await fields(page, f, 'initial_stock').count() === 0 && await fields(page, f, 'purchase_price').count() === 0,
    total: await fields(page, f, 'common_stock_total').count() === 1,
  };
  report.check(Object.values(state).every(Boolean),
    `${ctx.label} : « ${f('stock_mode_pool')} » → colonne « ${f('content')} » (focus), carte « ${f('common_section')} », lignes sans stock ni prix d'achat ${JSON.stringify(state)}`);
}

/**
 * Prix de vente estimé : nouveau libellé et son aide ; seau 4 kg à 90 € → 22,50 € / kg, « Utiliser »
 * (44 px) recopie 22.50 ; « Comment l'estimer ? » ouvre la fiche. Seau et champ remis comme avant.
 */
async function checkUsePrice(page, ctx, f, hints) {
  const selling = fields(page, f, 'common_selling_price', { unit: 'kg' });
  await fields(page, f, 'selling_price').first().fill('90');
  const line = hints.filter({ hasText: BUCKETS[0].name }).last();
  const use = line.getByRole('button');
  await use.click();
  const box = await use.boundingBox();
  const name = await use.getAttribute('aria-label') ?? '';
  const state = {
    label: await selling.count() === 1,
    help: await shown(page, f('common_selling_help')),
    line: /22[.,]50/.test(await line.innerText()),
    name: name.startsWith(f('use_price')) && /22[.,]50/.test(name) && name.includes(BUCKETS[0].name),
    target: (box?.height ?? 0) >= 43.5,
    value: await selling.inputValue() === '22.50',
  };
  report.check(Object.values(state).every(Boolean),
    `${ctx.label} : « ${f('common_selling_price', { unit: 'kg' })} » et son aide ; seau 4 kg à 90 € → « ${f('use_price')} » (44 px) recopie 22.50 ${JSON.stringify(state)}`);
  const link = page.getByRole('button', { name: f('estimate_how'), exact: true }).filter({ visible: true });
  const sheet = await checkEstimateSheet(page, ctx.locale, link);
  report.check(Object.values(sheet).every(Boolean),
    `${ctx.label} : « ${f('estimate_how')} » ouvre la fiche au clavier (retour vers la fiche Stock, deux avis sans « Votre choix », mention d'estimation), Échap la ferme et rend le focus ${JSON.stringify(sheet)}`);
  await fields(page, f, 'selling_price').first().fill(BUCKETS[0].price);
  await selling.fill('');
}

/** Trois seaux, stock commun ; sans prix de vente estimé la création est refusée, puis acceptée. */
async function fillCommon(page, t, ctx, nested) {
  const f = (key, values) => fmt(ctx.locale, `articles.form.${key}`, values);
  await visibleButton(page, f('format_add')).click();
  for (const [i, b] of BUCKETS.entries()) {
    await fields(page, f, 'format_name').nth(i).fill(b.name);
    await fields(page, f, 'content').nth(i).fill(b.content);
    await fields(page, f, 'selling_price').nth(i).fill(b.price);
  }
  await fields(page, f, 'common_stock_total').fill('100');
  await fields(page, f, 'threshold').fill('10');
  await fields(page, f, 'common_purchase_price', { unit: 'kg' }).fill(ctx.locale === 'fr' ? '6,50' : '6.50');
  const hints = page.locator('li').filter({ visible: true });
  const perFormat = await Promise.all(BUCKETS.map(async (b) => {
    const text = await hints.filter({ hasText: b.name }).last().innerText().catch(() => '');
    return new RegExp(b.perKg).test(text) && priceWords(f, 'kg').every((part) => text.includes(part))
      && text.includes(f('common_hint_estimate', { count: b.count, quantity: String(b.count) }));
  }));
  const state = {
    title: await shown(page, f('common_hints_title')),
    margin: await shown(page, f('formats_margin_range', { min: '35', max: '48' })),
    hints: perFormat.every(Boolean),
    footer: await shown(page, f('formats_count', { count: 3 })),
  };
  report.check(Object.values(state).every(Boolean),
    `${ctx.label} : 3 seaux 4/7/23 kg, 100 kg, achat 6,50 €/kg → « ${f('formats_margin_range', { min: '35', max: '48' })} », « ${f('common_hints_title')} », « ${f('common_hint_price', { unit: 'kg', price: '12,50 €' })} »… et estimation (25, 14, 4) ${JSON.stringify({ ...state, perFormat })}`);
  await checkUsePrice(page, ctx, f, hints);
  const submit = visibleButton(page, f('submit_create_formats', { count: 3 }));
  await submit.click();
  const error = page.getByText(f('pool_price_required'), { exact: true }).filter({ visible: true });
  const refused = await error.first().waitFor({ timeout: 4000 }).then(() => true, () => false) && page.url().endsWith('/products/new');
  report.check(refused, `${ctx.label} : sans prix de vente estimé → « ${f('pool_price_required')} », rien n'est envoyé`);
  await fields(page, f, 'common_selling_price', { unit: 'kg' }).fill('10');
  await shot(page, ctx, 'creation');
  await submit.click();
  await page.waitForURL(/\/products\/[0-9a-f-]{36}$/);
  await page.waitForLoadState('networkidle');
  nested.push(...await nestedInteractive(page));
  return page.url().split('/').pop();
}

/** Stock commun et formats relus dans l'API ; les formats sur la fiche. */
async function checkSaved(page, ctx, id) {
  const product = await api(page, `products/${id}/`);
  const pool = product.stock_pool;
  const variants = [...product.variants].sort((a, b) => a.position - b.position);
  // La fiche se charge après la redirection : attendre la liste des formats avant de la lire.
  await page.locator('main').getByText(BUCKETS.at(-1).name, { exact: true }).filter({ visible: true }).first()
    .waitFor().catch(() => {});
  const state = {
    pool: Boolean(pool) && pool.unit === 'kg' && Number(pool.stock_quantity) === 100 && Number(pool.selling_price) === 10
      && Number(pool.purchase_price) === 6.5 && Number(pool.low_stock_threshold) === 10,
    names: variants.map((v) => v.packaging_name).join() === BUCKETS.map((b) => b.name).join(),
    drawing: variants.every((v) => v.stock_source === pool?.id && v.unit === 'kg' && !v.is_stock_pool),
    contents: variants.map((v) => Number(v.base_quantity)).join() === '4,7,23',
    prices: variants.map((v) => Number(v.selling_price)).join() === '50,80,230',
    available: variants.map((v) => Number(v.available_quantity)).join() === '25,14,4',
    sheet: (await Promise.all(BUCKETS.map((b) => shown(page.locator('main'), b.name)))).every(Boolean),
  };
  report.check(Object.values(state).every(Boolean),
    `${ctx.label} : API — stock commun 100 kg (vente estimée 10 €/kg, achat 6,50, seuil 10), 3 formats qui y puisent (4/7/23 kg, 50/80/230 €, 25/14/4 disponibles), fiche ${JSON.stringify(state)}`);
  await shot(page, ctx, 'fiche');
  return pool;
}

/** Modification : stock actuel en lecture seule et lien d'entrée, plus de question ; un 4e format puise. */
async function editCommon(page, t, ctx, id, pool, nested) {
  const f = (key, values) => fmt(ctx.locale, `articles.form.${key}`, values);
  await goto(page, `/products/${id}/edit`, nested);
  const link = page.getByRole('link', { name: f('stock_in_link') }).filter({ visible: true });
  const state = {
    current: await page.locator('form output').filter({ hasText: /100/ }).filter({ visible: true }).count() >= 1,
    link: await link.count() === 1 && (await link.getAttribute('href'))?.endsWith(`variant=${pool.id}`),
    noQuestion: await page.getByRole('radio').count() === 0,
    readOnlyContents: await fields(page, f, 'content').count() === 0
      && await page.locator('form output').filter({ hasText: /\b23\b/ }).filter({ visible: true }).count() >= 1,
    noTotal: await fields(page, f, 'common_stock_total').count() === 0,
  };
  await shot(page, ctx, 'modification');
  await visibleButton(page, f('format_add')).click();
  await fields(page, f, 'format_name').nth(3).fill('Seau 10 kg');
  await fields(page, f, 'content').first().fill('10');
  await fields(page, f, 'selling_price').nth(3).fill('110');
  await visibleButton(page, f('submit_edit')).click();
  await page.waitForURL(new RegExp(`/products/${id}$`));
  const saved = (await api(page, `products/${id}/`)).variants.find((v) => v.packaging_name === 'Seau 10 kg');
  state.added = Boolean(saved) && saved.stock_source === pool.id && Number(saved.base_quantity) === 10 && Number(saved.available_quantity) === 10;
  report.check(Object.values(state).every(Boolean),
    `${ctx.label} : modification — stock actuel 100 kg en lecture seule avec « ${f('stock_in_link')} », ni question ni stock total, contenus en lecture seule ; « Seau 10 kg » ajouté puise dans le stock commun ${JSON.stringify(state)}`);
}

/** Un seul format qui puise (créé par l'API) : en modification, pas de « Revenir à un format unique ». */
async function singleDrawing(page, ctx, nested, cleanup) {
  const f = (key, values) => fmt(ctx.locale, `articles.form.${key}`, values);
  const product = await api(page, 'products/', {
    method: 'POST',
    data: {
      name: `Audit miel seul ${Date.now()}`, type: 'product', description: '',
      variants: [{ packaging_name: 'Seau 5 kg', unit: 'kg', base_quantity: '5', uses_common_stock: true, selling_price: '60', is_active: true }],
      stock_pool: { unit: 'kg', initial_stock: '20', selling_price: '12' },
    },
  });
  cleanup.push(product.id);
  await goto(page, `/products/${product.id}/edit`, nested);
  const state = {
    pool: Boolean(product.stock_pool) && product.variants.length === 1 && product.variants[0].stock_source === product.stock_pool.id,
    rows: await page.locator('form output').filter({ hasText: /\b5\b/ }).filter({ visible: true }).count() >= 1
      && await fields(page, f, 'format_name').count() === 1,
    section: await shown(page, f('common_section')),
    noSingle: await page.getByRole('button', { name: f('formats_single'), exact: true }).count() === 0,
  };
  report.check(Object.values(state).every(Boolean),
    `${ctx.label} : modification d'un article en stock commun à un seul format qui puise — pas de « ${f('formats_single')} » ${JSON.stringify(state)}`);
}

async function run(page, t, ctx, nested, cleanup) {
  try {
    await goto(page, '/products/new', nested);
    await textbox(page, t('articles.form.name')).fill(`Audit miel ${Date.now()}`);
    const pool = await askQuestion(page, t, ctx);
    await chooseCommon(page, t, ctx, pool);
    const id = await fillCommon(page, t, ctx, nested);
    cleanup.push(id);
    const saved = await checkSaved(page, ctx, id);
    await editCommon(page, t, ctx, id, saved, nested);
    await singleDrawing(page, ctx, nested, cleanup);
  } catch (error) {
    report.check(false, `${ctx.label} : parcours interrompu — ${error.message.split('\n').slice(0, process.env.DEBUG ? 6 : 1).join('\n')}`);
    await shot(page, ctx, 'interrompu');
  }
}

const browser = await launch();
try {
  for (const viewport of VIEWPORTS) {
    const { ctx, page, watch, setLocale, setTheme } = await openSession(browser, viewport);
    const cleanup = [];
    for (const locale of ['fr', 'ar']) {
      for (const theme of ['light', 'dark']) {
        if (!inMatrix(viewport, locale, theme)) continue;
        const label = `${viewport.name}px ${locale} ${theme === 'dark' ? 'sombre' : 'clair'}`;
        console.log(`\n=== ${label}`);
        await setLocale(locale);
        setTheme(theme);
        watch.setLabel(label);
        const before = watch.problems.length;
        const nested = [];
        await run(page, (key) => msg(locale, key), { label, viewport, locale, theme }, nested, cleanup);
        const problems = [...watch.problems.slice(before), ...nested.map((n) => `imbriqué : ${n}`)];
        report.check(problems.length === 0, `${label} : console propre, aucun élément imbriqué${problems.map((p) => `\n      ${p}`).join('')}`);
      }
    }
    await deactivate(page, cleanup);
    await ctx.close();
  }
} finally {
  await browser.close();
}
report.finish();
