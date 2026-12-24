/**
 * Audit du passage d'un article existant au stock commun (lot 5), en smoke (1440 fr clair, 360 ar
 * sombre). Articles créés par l'API, formats vendus à la pièce Seau 4 kg, Seau 7 kg (et Seau 23 kg),
 * achat 8,00 €/kg (32, 56 et 184 €), vente 50, 80 et 230 € :
 *  - nominal, miel (5, 1 et 1 seaux : 50 kg) : « ⋯ » › « Passer au stock commun », kg proposé (lu
 *    dans le nom des seaux, pourtant vendus à la pièce), contenus 4, 7 et 23 kg ; l'aperçu donne
 *    50 kg, achat 400,00 €, vente 560,00 € ; prix de vente estimé 11,20 €/kg (vide au départ ;
 *    « Prix de vente estimé par kg, pour la zakât » et son aide ; « Utiliser » sur le seau de 7 kg
 *    recopie 11.43, arrondi du serveur ; « Comment l'estimer ? » ouvre la fiche par-dessus la feuille,
 *    Échap ne ferme qu'elle et rend le focus) : aucun écart, donc aucune case ; l'étape 2 nomme
 *    l'unité (« … au stock commun en kg : 50 kg ») ; après confirmation, 400,00 € (achat) au centime
 *    sur la page Stock (colonne Valeur, 1440px), la fiche et la zakat, 560,00 € (vente) sur la zakat ;
 *    l'action n'est plus proposée ;
 *  - écart (2 et 1 seaux : 15 kg, vente 180,00 €) : à 13,00 €/kg la vente passe à 195,00 € ; la case
 *    « J'ai pris connaissance de l'écart de valeur » est obligatoire, « Passer au stock commun » est
 *    désactivé sans elle, puis la conversion aboutit ;
 *  - refus : une commande à préparer (créée par l'API) réserve un seau : son numéro est listé à
 *    l'étape 1, « Continuer » reste désactivé ;
 *  - stock changé entre l'aperçu et la confirmation (entrée de stock par l'API) : retour à l'étape 1,
 *    « Le stock a changé pendant votre saisie », aperçu relu (22 kg → 26 kg) ;
 *  - pièces, œufs à la pièce, en boîte de 6 et de 12 (10, 4 et 3) : la pièce est proposée (tous les
 *    formats sont à la pièce, aucun nom ne porte de poids ni de volume), avec son exemple
 *    et « À utiliser quand… », sans menu d'unité de contenu ; contenus 1, 6 et 12 : 70 pièces, sans
 *    unité (B3), « Vente par pièce », achat 21,00 €, vente 30,80 € ; à 0,44 € la pièce, aucun écart ;
 *    l'étape 2 dit « … au stock commun en pièces : 70 » ; stock commun de 70 en pièces, la boîte de 12 en contient 12 ;
 *  - mixte (pièce, boîte de 6, vrac en kg) : kg proposé ; en pièces, le vrac est refusé (case
 *    désactivée, « … stock commun en pièces »), les deux autres restent cochés.
 * Nettoyage : commande annulée, articles désactivés, fiche de zakat supprimée.
 * Zakat (12e) : accord donné par l'API au début, retiré à la fin (le retrait efface profil et fiches).
 */
import { BASE, VIEWPORTS, createReport, inMatrix, launch, openSession } from './lib/session.mjs';
import { fmt, msg } from './lib/messages.mjs';
import { checkEstimateSheet } from './lib/basis.mjs';
import { api, deactivate } from './lib/products.mjs';

const report = createReport();
const CALCS = 'zakat/calculations/';
const CONSENT = 'zakat/consent/';
const CHOICES = {
  calendar: 'hijri', nisab_method: 'silver', nisab_unit_price: '1000.00',
  stock_valuation: 'sale', receivables_mode: 'yearly', debts_mode: 'all',
};
const BUCKETS = { 'Seau 4 kg': ['4', '50.00', '32.00'], 'Seau 7 kg': ['7', '80.00', '56.00'], 'Seau 23 kg': ['23', '230.00', '184.00'] };
const visible = (locator) => locator.filter({ visible: true });
/** Texte lisible : sans marques de direction ni isolats, espaces insécables ramenées à l'espace. */
const flat = (text) => text.replace(/[؜‎‏⁦-⁩]/g, '').replace(/[  ]/g, ' ').replace(/\s+/g, ' ').trim();
const textOf = async (locator) => (await locator.count() ? flat(await locator.first().innerText()) : '');
const isoDay = (offset) => new Date(Date.now() + offset * 86_400_000).toISOString().slice(0, 10);
const shot = (page, ctx, step) => page.screenshot({ path: `results/common-stock-convert-${step}-${ctx.viewport.name}-${ctx.locale}-${ctx.theme}.png`, fullPage: true });

/** Montant tel que l'app le formate (formatMoney : symbole court, 2 décimales, chiffres latins en arabe). */
const moneyIn = (page, locale) => async (value) => flat(await page.evaluate(([l, v]) => new Intl.NumberFormat(l === 'ar' ? 'ar-u-nu-latn' : l, {
  style: 'currency', currency: 'EUR', currencyDisplay: 'narrowSymbol', minimumFractionDigits: 2, maximumFractionDigits: 2,
}).format(v), [locale, value]));

/** `check()` vrai avant `timeout` ms (sondé toutes les 100 ms) : true, sinon false. */
async function until(check, timeout = 8000) {
  for (const start = Date.now(); Date.now() - start < timeout; await new Promise((r) => setTimeout(r, 100))) {
    if (await check().catch(() => false)) return true;
  }
  return false;
}

async function goto(page, path) {
  await page.goto(`${BASE}${path}`);
  await page.waitForLoadState('networkidle');
}

/** Article et ses formats (`rows` : [nom, unité, contenu, stock, vente, achat]), chacun avec son stock initial. */
async function createArticle(page, name, rows) {
  const format = ([packaging_name, unit, base_quantity, , selling_price, purchase_price]) => (
    { packaging_name, unit, base_quantity, selling_price, purchase_price }
  );
  const [first, ...others] = rows;
  const product = await api(page, 'products/', {
    method: 'POST', data: { name, type: 'product', description: '', variant: format(first), initial_stock: first[3] },
  });
  for (const row of others) {
    await api(page, `products/${product.id}/variants/`, { method: 'POST', data: { ...format(row), initial_stock: row[3] } });
  }
  return api(page, `products/${product.id}/`);
}

/** Article à la pièce, un format par seau (`stocks` : nom du seau → stock). */
const createBuckets = (page, name, stocks) => createArticle(page, name, Object.entries(stocks).map(([packaging, stock]) => {
  const [, selling, purchase] = BUCKETS[packaging];
  return [packaging, 'piece', '1', String(stock), selling, purchase];
}));

/** Fiche de l'article, menu « ⋯ » › « Passer au stock commun » : la feuille ouverte, ou null si l'action manque. */
async function openSheet(page, ctx, product) {
  await goto(page, `/products/${product.id}`);
  await visible(page.getByRole('button', { name: msg(ctx.locale, 'ui.detail.more_actions'), exact: true })).first().click();
  const items = ctx.viewport.mobile ? page.getByRole('dialog').getByRole('button') : page.getByRole('menuitem');
  const item = visible(items.filter({ hasText: msg(ctx.locale, 'articles.convert.menu') }));
  if (!await until(async () => await item.count() > 0, 2000)) {
    await page.keyboard.press('Escape');
    return null;
  }
  await item.first().click();
  const sheet = page.getByRole('dialog', { name: msg(ctx.locale, 'articles.convert.title') });
  await sheet.waitFor();
  return sheet;
}

const unitBox = (sheet, ctx) => sheet.getByRole('combobox', { name: msg(ctx.locale, 'articles.convert.unit'), exact: true });

/** Unité du stock commun choisie dans le menu de la feuille. */
async function chooseUnit(page, sheet, ctx, unit) {
  await unitBox(sheet, ctx).click();
  await page.getByRole('option', { name: fmt(ctx.locale, 'articles.form.unit_short', { unit }), exact: true }).click();
}

/** Étape 1 : stock commun en kg, contenu de chaque seau, prix de vente estimé ; attend l'aperçu (total affiché). */
async function fillFormats(page, sheet, ctx, formats, selling) {
  await chooseUnit(page, sheet, ctx, 'kg');
  for (const packaging of formats) {
    await sheet.getByLabel(fmt(ctx.locale, 'articles.convert.content', { format: packaging, unit: 'kg' })).fill(BUCKETS[packaging][0]);
  }
  await sheet.getByLabel(fmt(ctx.locale, 'articles.form.common_selling_price', { unit: 'kg' })).fill(selling);
  await sheet.getByText(msg(ctx.locale, 'articles.convert.total')).waitFor();
}

/**
 * Prix de vente estimé : libellé et aide ; « Utiliser » (44 px) sur la ligne du seau de 7 kg recopie
 * le prix par kg arrondi par le serveur (80 / 7 = 11.43) ; « Comment l'estimer ? » ouvre la fiche
 * par-dessus la feuille, qui reste ouverte après Échap. Le prix saisi (`selling`) est remis ensuite.
 */
async function checkUsePrice(page, sheet, ctx, selling) {
  const f = (key, values) => fmt(ctx.locale, `articles.form.${key}`, values);
  const field = sheet.getByLabel(f('common_selling_price', { unit: 'kg' }));
  const row = sheet.getByRole('listitem').filter({ hasText: 'Seau 7 kg' });
  const use = row.getByRole('button').filter({ hasText: f('use_price') });
  await use.click();
  // La ligne seule : en pleine page, la feuille se recale sur la fin de son contenu.
  await row.screenshot({ path: `results/common-stock-convert-utiliser-${ctx.viewport.name}-${ctx.locale}-${ctx.theme}.png` });
  const box = await use.boundingBox();
  const name = await use.getAttribute('aria-label') ?? '';
  const state = {
    help: await sheet.getByText(f('common_selling_help'), { exact: true }).count() === 1,
    name: name.startsWith(f('use_price')) && /11[.,]43/.test(name) && name.includes('Seau 7 kg'),
    target: (box?.height ?? 0) >= 43.5,
    value: await field.inputValue() === '11.43',
  };
  report.check(Object.values(state).every(Boolean),
    `${ctx.label} : « ${f('common_selling_price', { unit: 'kg' })} » et son aide ; « ${f('use_price')} » (44 px) sur le seau de 7 kg recopie 11.43 ${JSON.stringify(state)}`);
  const link = sheet.getByRole('button', { name: f('estimate_how'), exact: true });
  const basis = await checkEstimateSheet(page, ctx.locale, link, sheet);
  report.check(Object.values(basis).every(Boolean),
    `${ctx.label} : « ${f('estimate_how')} » ouvre la fiche par-dessus la feuille (retour vers la fiche Stock, deux avis sans « Votre choix », mention d'estimation), Échap ne ferme qu'elle et rend le focus ${JSON.stringify(basis)}`);
  await field.fill(selling);
}

const button = (sheet, ctx, key) => sheet.getByRole('button', { name: msg(ctx.locale, `articles.convert.${key}`), exact: true });
const kg = (ctx, quantity) => flat(fmt(ctx.locale, 'stock.common.quantity_unit', { unit: 'kg', quantity }));

async function nominal(page, ctx, money, created, stamp) {
  const name = `Conversion miel ${stamp}`;
  const product = await createBuckets(page, name, { 'Seau 4 kg': 5, 'Seau 7 kg': 1, 'Seau 23 kg': 1 });
  created.products.push(product.id);
  const sheet = await openSheet(page, ctx, product);
  if (!sheet) return report.check(false, `${ctx.label} : « ${msg(ctx.locale, 'articles.convert.menu')} » absent du menu « ⋯ »`);
  // Seaux vendus à la pièce, « 4 kg » dans le nom : kg est proposé, le prix est vide.
  const kgProposed = flat(await unitBox(sheet, ctx).innerText()) === fmt(ctx.locale, 'articles.form.unit_short', { unit: 'kg' });
  const sellingEmpty = await sheet.getByLabel(fmt(ctx.locale, 'articles.form.common_selling_price', { unit: 'kg' })).inputValue() === '';
  await fillFormats(page, sheet, ctx, Object.keys(BUCKETS), '11.20');
  const preview = await textOf(sheet);
  const [purchase, sale] = [await money(400), await money(560)];
  const proposed = await sheet.getByLabel(fmt(ctx.locale, 'articles.form.common_purchase_price', { unit: 'kg' })).inputValue();
  report.check(kgProposed && sellingEmpty && preview.includes(kg(ctx, '50')) && preview.includes(purchase) && preview.includes(sale) && proposed === '8.00',
    `${ctx.label} : nominal, aperçu — kg proposé (seaux), 50 kg, achat ${purchase}, vente ${sale}, prix d'achat proposé 8.00, prix de vente vide au départ ${JSON.stringify({ kgProposed, sellingEmpty, proposed })}`);
  await checkUsePrice(page, sheet, ctx, '11.20');
  await until(() => button(sheet, ctx, 'continue').isEnabled());
  await button(sheet, ctx, 'continue').click();
  await button(sheet, ctx, 'confirm').waitFor();
  const step2 = await textOf(sheet);
  const noBox = await sheet.getByLabel(msg(ctx.locale, 'articles.convert.gap_ack')).count() === 0;
  const summary = flat(fmt(ctx.locale, 'articles.convert.summary', { formats: 3, unit: 'kg', quantity: kg(ctx, '50') }));
  report.check(noBox && step2.includes(summary) && step2.includes(purchase) && step2.includes(sale) && step2.includes(msg(ctx.locale, 'articles.convert.definitive')),
    `${ctx.label} : nominal, étape 2 — « ${summary} », après : achat ${purchase}, vente ${sale}, aucune case d'écart, texte « définitif »`);
  await shot(page, ctx, 'confirmer');
  await button(sheet, ctx, 'confirm').click();
  const closed = await until(async () => await sheet.count() === 0);
  const detail = await api(page, `products/${product.id}/`);
  report.check(closed && detail.stock_pool?.stock_quantity === '50.000' && detail.purchase_value === '400.00',
    `${ctx.label} : nominal, conversion — stock commun 50 kg, valeur d'achat 400.00 ${JSON.stringify({ closed, pool: detail.stock_pool?.stock_quantity, value: detail.purchase_value })}`);
  await checkValues(page, ctx, money, detail, { purchase, sale });
}

/** Valeur après conversion, au centime : page Stock (1440px), fiche, zakat (vente puis achat) ; plus d'action « Passer au stock commun ». */
async function checkValues(page, ctx, money, product, { purchase, sale }) {
  const state = {};
  if (!ctx.viewport.mobile) {
    await goto(page, '/stock');
    state.stock = (await textOf(visible(page.locator('main tr').filter({ hasText: product.name })))).includes(purchase);
  }
  const reopened = await openSheet(page, ctx, product);
  state.menu = reopened === null;
  const label = msg(ctx.locale, 'articles.sheet.purchase_value');
  state.sheet = (await textOf(visible(page.locator('main dl > div').filter({ hasText: label })))).includes(purchase);
  for (const calc of (await api(page, CALCS)).results) await api(page, `${CALCS}${calc.id}/`, { method: 'DELETE' });
  let calc = await api(page, CALCS, { method: 'POST', data: { choices: CHOICES, reference_date: isoDay(30), current_step: 2 } });
  for (const [valuation, expected] of [['sale', sale], ['purchase', purchase]]) {
    calc = await api(page, `${CALCS}${calc.id}/`, { method: 'PATCH', data: { version: calc.version, choices: { ...CHOICES, stock_valuation: valuation } } });
    await goto(page, `/zakat/${calc.id}?etape=3`);
    const row = visible(page.locator('main tr, main li').filter({ hasText: product.name }));
    await row.first().waitFor();
    state[`zakat ${valuation}`] = (await textOf(row)).includes(expected);
  }
  report.check(Object.values(state).every(Boolean),
    `${ctx.label} : nominal, valeurs — achat ${purchase} (page Stock, fiche, zakat), vente ${sale} (zakat), action retirée ${JSON.stringify(state)}`);
}

async function gap(page, ctx, money, created, stamp) {
  const product = await createBuckets(page, `Conversion écart ${stamp}`, { 'Seau 4 kg': 2, 'Seau 7 kg': 1 });
  created.products.push(product.id);
  const sheet = await openSheet(page, ctx, product);
  await fillFormats(page, sheet, ctx, ['Seau 4 kg', 'Seau 7 kg'], '13.00');
  await until(() => button(sheet, ctx, 'continue').isEnabled());
  await button(sheet, ctx, 'continue').click();
  const box = sheet.getByLabel(msg(ctx.locale, 'articles.convert.gap_ack'));
  await box.waitFor();
  const step2 = await textOf(sheet);
  const disabled = await button(sheet, ctx, 'confirm').isDisabled();
  await box.check();
  const enabled = await button(sheet, ctx, 'confirm').isEnabled();
  report.check(disabled && enabled && step2.includes(await money(180)) && step2.includes(await money(195)),
    `${ctx.label} : écart — vente ${await money(180)} → ${await money(195)}, bouton désactivé sans la case, activé avec ${JSON.stringify({ disabled, enabled })}`);
  await shot(page, ctx, 'ecart');
  await button(sheet, ctx, 'confirm').click();
  const closed = await until(async () => await sheet.count() === 0);
  const pool = (await api(page, `products/${product.id}/`)).stock_pool;
  report.check(closed && pool?.stock_quantity === '15.000', `${ctx.label} : écart reconnu — conversion enregistrée, 15 kg ${JSON.stringify({ closed, pool: pool?.stock_quantity })}`);
}

async function openOrders(page, ctx, created, stamp) {
  const product = await createBuckets(page, `Conversion commande ${stamp}`, { 'Seau 4 kg': 2, 'Seau 7 kg': 2 });
  created.products.push(product.id);
  const seau = product.variants.find((v) => v.packaging_name === 'Seau 4 kg');
  const order = await api(page, 'orders/', { method: 'POST', data: { items: [{ variant: seau.id, quantity: 1 }] } });
  created.orders.push(order.id);
  const sheet = await openSheet(page, ctx, product);
  await fillFormats(page, sheet, ctx, ['Seau 4 kg', 'Seau 7 kg'], '12.00');
  const listed = await until(async () => (await textOf(sheet)).includes(order.order_number));
  await shot(page, ctx, 'commandes');
  const text = await textOf(sheet);
  const disabled = await button(sheet, ctx, 'continue').isDisabled();
  report.check(listed && disabled && text.includes(msg(ctx.locale, 'articles.convert.open_orders_text')),
    `${ctx.label} : refus — commande ${order.order_number} listée à l'étape 1, « ${msg(ctx.locale, 'articles.convert.continue')} » désactivé ${JSON.stringify({ listed, disabled })}`);
  await button(sheet, ctx, 'cancel').click();
}

async function stale(page, ctx, created, stamp) {
  const product = await createBuckets(page, `Conversion relue ${stamp}`, { 'Seau 4 kg': 2, 'Seau 7 kg': 2 });
  created.products.push(product.id);
  const sheet = await openSheet(page, ctx, product);
  await fillFormats(page, sheet, ctx, ['Seau 4 kg', 'Seau 7 kg'], '12.00');
  const before = (await textOf(sheet)).includes(kg(ctx, '22'));
  await until(() => button(sheet, ctx, 'continue').isEnabled());
  await button(sheet, ctx, 'continue').click();
  // 22 kg × 12,00 = 264 contre 260 avant : écart, la case est requise pour confirmer.
  await sheet.getByLabel(msg(ctx.locale, 'articles.convert.gap_ack')).check();
  const seau = product.variants.find((v) => v.packaging_name === 'Seau 4 kg');
  await api(page, 'stock/entries/', { method: 'POST', data: { lines: [{ variant: seau.id, quantity: '1' }] } });
  await button(sheet, ctx, 'confirm').click();
  const notice = await until(async () => (await textOf(sheet)).includes(msg(ctx.locale, 'articles.convert.stale')));
  const reread = await until(async () => (await textOf(sheet)).includes(kg(ctx, '26')));
  const pool = (await api(page, `products/${product.id}/`)).stock_pool;
  report.check(before && notice && reread && pool === null,
    `${ctx.label} : stock changé — retour à l'étape 1, « ${msg(ctx.locale, 'articles.convert.stale')} », aperçu relu 22 kg → 26 kg, rien d'enregistré ${JSON.stringify({ before, notice, reread })}`);
  await button(sheet, ctx, 'cancel').click();
}

const EGGS = [['Pièce', '1', '10', '0.50', '0.30'], ['Boîte de 6', '6', '4', '2.70', '1.80'], ['Boîte de 12', '12', '3', '5.00', '3.60']];
const dd = (sheet, ctx, key) => sheet.locator('dt').filter({ hasText: msg(ctx.locale, `articles.convert.${key}`) }).locator('xpath=following-sibling::dd[1]');

/** Œufs : pièce proposée, contenus en pièces sans menu d'unité, 70 pièces sans unité (B3), aucun écart à 0,44 €. */
async function pieces(page, ctx, money, created, stamp) {
  const f = (key, values) => fmt(ctx.locale, key, values);
  const product = await createArticle(page, `Conversion œufs ${stamp}`, EGGS.map(([name, , stock, selling, purchase]) => [name, 'piece', '1', stock, selling, purchase]));
  created.products.push(product.id);
  const sheet = await openSheet(page, ctx, product);
  const intro = {
    unit: flat(await unitBox(sheet, ctx).innerText()) === f('articles.form.unit_short', { unit: 'piece' }),
    help: await sheet.getByText(f('articles.convert.unit_help', { unit: 'piece' }), { exact: true }).count() === 1,
    when: await sheet.getByText(msg(ctx.locale, 'articles.convert.piece_when'), { exact: true }).count() === 1,
    noContentUnit: await sheet.getByRole('combobox', { name: msg(ctx.locale, 'articles.convert.content_unit'), exact: true }).count() === 0,
  };
  for (const [name, content] of EGGS) await sheet.getByLabel(f('articles.convert.content', { format: name, unit: 'piece' })).fill(content);
  await sheet.getByLabel(f('articles.form.common_selling_price', { unit: 'piece' })).fill('0.44');
  await sheet.getByText(msg(ctx.locale, 'articles.convert.total')).waitFor();
  const text = await textOf(sheet);
  const [purchase, sale] = [await money(21), await money(30.8)];
  const preview = {
    total: flat(await dd(sheet, ctx, 'total').innerText()) === '70',
    values: text.includes(purchase) && text.includes(sale),
    proposed: await sheet.getByLabel(f('articles.form.common_purchase_price', { unit: 'piece' })).inputValue() === '0.30',
    perPiece: await sheet.getByText(f('articles.convert.unit_price', { unit: 'piece' }), { exact: true }).count() === 3,
    raw: !/\bpiece\b/.test(text),
  };
  report.check(Object.values(intro).every(Boolean) && Object.values(preview).every(Boolean),
    `${ctx.label} : pièces — pièce proposée, exemple et « À utiliser quand… », pas de menu d'unité de contenu ; 1, 6 et 12 : 70 sans unité, achat ${purchase}, vente ${sale}, achat proposé 0.30 ${JSON.stringify({ ...intro, ...preview })}`);
  await shot(page, ctx, 'pieces');
  await until(() => button(sheet, ctx, 'continue').isEnabled());
  await button(sheet, ctx, 'continue').click();
  await button(sheet, ctx, 'confirm').waitFor();
  const summary = flat(fmt(ctx.locale, 'articles.convert.summary', { formats: 3, unit: 'piece', quantity: '70' }));
  const named = (await textOf(sheet)).includes(summary);
  const noBox = await sheet.getByLabel(msg(ctx.locale, 'articles.convert.gap_ack')).count() === 0;
  await shot(page, ctx, 'pieces-confirmer');
  await button(sheet, ctx, 'confirm').click();
  const closed = await until(async () => await sheet.count() === 0);
  const detail = await api(page, `products/${product.id}/`);
  const box = detail.variants.find((v) => v.packaging_name === 'Boîte de 12');
  report.check(named && noBox && closed && detail.stock_pool?.unit === 'piece' && detail.stock_pool?.stock_quantity === '70.000' && box?.base_quantity === '12.000',
    `${ctx.label} : pièces, conversion — étape 2 « ${summary} », aucun écart, stock commun de 70 en pièces, boîte de 12 = 12 ${JSON.stringify({ named, noBox, closed, pool: detail.stock_pool, box: box?.base_quantity })}`);
}

/** Pièce, boîte de 6 et vrac en kg : kg proposé ; en pièces, le vrac est refusé, les deux autres restent cochés. */
async function mixed(page, ctx, created, stamp) {
  const product = await createArticle(page, `Conversion mixte ${stamp}`, [
    ['Pièce', 'piece', '1', '10', '0.50', '0.30'], ['Boîte de 6', 'piece', '1', '4', '2.70', '1.80'], ['Vrac', 'kg', '1', '5', '8.00', '5.00'],
  ]);
  created.products.push(product.id);
  const sheet = await openSheet(page, ctx, product);
  const kgFirst = flat(await unitBox(sheet, ctx).innerText()) === fmt(ctx.locale, 'articles.form.unit_short', { unit: 'kg' });
  await chooseUnit(page, sheet, ctx, 'piece');
  // Par le nom du format seul : « Nombre de pièces dans… » contient aussi « pièce ».
  const row = (name) => sheet.getByRole('listitem').filter({ has: page.getByText(name, { exact: true }) });
  const message = fmt(ctx.locale, 'articles.convert.other_family', { unit: 'kg', pool: 'piece' });
  const state = {
    kgFirst,
    refused: await row('Vrac').getByRole('checkbox').isDisabled() && await row('Vrac').getByText(message, { exact: true }).count() === 1,
    others: await row('Pièce').getByRole('checkbox').isChecked() && await row('Boîte de 6').getByRole('checkbox').isChecked(),
  };
  report.check(Object.values(state).every(Boolean),
    `${ctx.label} : mixte — kg proposé ; en pièces, le vrac est refusé (« ${message} »), les autres restent cochés ${JSON.stringify(state)}`);
  await row('Vrac').screenshot({ path: `results/common-stock-convert-mixte-${ctx.viewport.name}-${ctx.locale}-${ctx.theme}.png` });
  await button(sheet, ctx, 'cancel').click();
}

async function run(page, ctx, created) {
  const money = moneyIn(page, ctx.locale);
  const stamp = String(Date.now()).slice(-6);
  await nominal(page, ctx, money, created, stamp);
  await gap(page, ctx, money, created, stamp);
  await openOrders(page, ctx, created, stamp);
  await stale(page, ctx, created, stamp);
  await pieces(page, ctx, money, created, stamp);
  await mixed(page, ctx, created, stamp);
}

const browser = await launch();
try {
  for (const viewport of VIEWPORTS) {
    const { ctx, page, watch, setLocale, setTheme } = await openSession(browser, viewport);
    await api(page, CONSENT, { method: 'POST', data: { accept: true } });
    for (const locale of ['fr', 'ar']) {
      for (const theme of ['light', 'dark']) {
        if (!inMatrix(viewport, locale, theme)) continue;
        const label = `${viewport.name}px ${locale} ${theme === 'dark' ? 'sombre' : 'clair'}`;
        console.log(`\n=== ${label}`);
        await setLocale(locale);
        setTheme(theme);
        watch.setLabel(label);
        const before = watch.problems.length;
        const created = { products: [], orders: [] };
        const context = { label, viewport, locale, theme };
        try {
          await run(page, context, created);
        } catch (error) {
          report.check(false, `${label} : parcours interrompu (${page.url()}) — ${error.message.split('\n').slice(0, process.env.DEBUG ? 6 : 1).join('\n')}`);
          await shot(page, context, 'interrompu');
        } finally {
          for (const id of created.orders) await api(page, `orders/${id}/status/`, { method: 'POST', data: { status: 'cancelled' } }).catch(() => {});
          await deactivate(page, created.products).catch(() => {});
          for (const calc of (await api(page, CALCS)).results) await api(page, `${CALCS}${calc.id}/`, { method: 'DELETE' }).catch(() => {});
        }
        // Le 409 `stale` de la confirmation est provoqué par l'audit (entrée de stock pendant l'étape 2).
        const provoked = (p) => /status of 409 .*\/api\/proxy\/products\/[0-9a-f-]{36}\/common-stock-conversion\/?\)/.test(p);
        const problems = watch.problems.slice(before).filter((p) => !provoked(p));
        report.check(problems.length === 0, `${label} : console propre${problems.map((p) => `\n      ${p}`).join('')}`);
      }
    }
    await api(page, CONSENT, { method: 'DELETE' });
    await ctx.close();
  }
} finally {
  await browser.close();
}
report.finish();
