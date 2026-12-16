/**
 * Audit des écrans qui lisent le stock commun (lot 4a), à 1440px et 360px, en clair et en sombre,
 * en français et en arabe. Deux articles créés par l'API : « miel » (stock commun de 6 kg, seuil
 * 10 kg, achat 6,50 €/kg, formats Seau 4 kg et Pot 1 kg qui y puisent) et « lin » (mixte : Coupon
 * 4 kg qui puise, Taille S compté à part, 3 en stock).
 * - fiche du miel : « 6 kg » en stock commun, « environ 1 disponible » / « environ 6 disponibles »
 *   sur les formats, aucun « + Entrée » sur un format qui puise, seuil « 10 kg », prix d'achat
 *   « 6,50 € / kg » sans marge (le prix par kg du stock commun est estimé pour la zakât), mouvement « Stock commun, … » ; l'action principale ouvre l'entrée
 *   rapide du stock commun (+2 kg → 8 kg) ;
 * - fiche du lin : « et 3 sur le format compté à part », un seul « + Entrée » (Taille S), l'action
 *   principale mène à l'entrée complète (deux stocks) ;
 * - page Stock : une ligne « Stock commun » en kg (aucune ligne de format qui puise), formats qui
 *   puisent sous la ligne (« Seau 4 kg : environ 2 ») ; la recherche par le code-barres du seau
 *   trouve la ligne « via Seau 4 kg » ; mouvements « Stock commun », « +2 kg » ; « N formats suivis »
 *   compte les formats (4 de plus : les 3 qui puisent et Taille S), pas le stock commun (3 lignes de plus) ;
 * - liste des articles : « 8 kg » pour le miel, « 20 kg » pour le lin (jamais 23 : les 3 pièces de
 *   Taille S ne s'ajoutent pas aux kg) ;
 * - nouvelle commande, avant la vente : « Environ 2 disponibles » (Seau 4 kg), « Environ 8
 *   disponibles » (Pot 1 kg), jamais le stock commun dans le sélecteur (2 formats) ;
 * - accueil : une vente de 5 seaux passe le stock commun à −12 kg ; il apparaît une seule fois dans
 *   « Stock faible », en kg, nommé « Stock commun » ;
 * - le stock commun n'apparaît jamais sur la page publique (aperçu : prix du premier format, 50 €, et
 *   non le prix de référence au kg).
 * Captures (fiche, stock, accueil) dans `results/common-stock-pages-*.png`.
 * Nettoyage : commande annulée, article retiré de la page publique, articles désactivés.
 */
import { BASE, VIEWPORTS, createReport, inMatrix, launch, openSession } from './lib/session.mjs';
import { fmt, msg } from './lib/messages.mjs';
import { api, deactivate } from './lib/products.mjs';
import { nestedInteractive } from './lib/watch.mjs';

const report = createReport();
const visible = (locator) => locator.filter({ visible: true });
const button = (scope, name) => visible(scope.getByRole('button', { name, exact: true }));
/** Texte lisible : sans marques de direction (ALM, LRM, RLM, isolats), espaces insécables ramenées à l'espace. */
const flat = (text) => text.replace(/[؜‎‏⁦-⁩]/g, '').replace(/[  ]/g, ' ').replace(/\s+/g, ' ');
const mainText = async (page) => flat(await page.locator('main').first().innerText());
const shot = (page, ctx, step) => page.screenshot({ path: `results/common-stock-pages-${step}-${ctx.viewport.name}-${ctx.locale}-${ctx.theme}.png`, fullPage: true });
/** Ce qui suit `{price}` dans un message (« / kg », « , marge 46 % ») : le montant dépend du formatage monétaire. */
const after = (text) => text.split('\u0000')[1];

async function goto(page, path, nested) {
  await page.goto(`${BASE}${path}`);
  await page.waitForLoadState('networkidle');
  nested.push(...await nestedInteractive(page));
}

/** Les deux articles du parcours ; même création que `singleDrawing` d'audit-common-stock (deuxième copie). */
async function createArticles(page, stamp) {
  const barcode = `29${String(stamp).slice(-11)}`;
  const drawing = (name, content, price, extra = {}) => ({
    packaging_name: name, unit: 'kg', base_quantity: content, uses_common_stock: true, selling_price: price, is_active: true, ...extra,
  });
  const honey = await api(page, 'products/', {
    method: 'POST',
    data: {
      name: `Audit miel pages ${stamp}`, type: 'product', description: '',
      variants: [drawing('Seau 4 kg', '4', '50', { barcode }), drawing('Pot 1 kg', '1', '14')],
      stock_pool: { unit: 'kg', initial_stock: '6', selling_price: '12', purchase_price: '6.50', low_stock_threshold: '10' },
    },
  });
  const linen = await api(page, 'products/', {
    method: 'POST',
    data: {
      name: `Audit lin pages ${stamp}`, type: 'product', description: '',
      variants: [
        { packaging_name: 'Taille S', unit: 'piece', base_quantity: '1', selling_price: '30', is_active: true, initial_stock: '3' },
        drawing('Coupon 4 kg', '4', '20'),
      ],
      stock_pool: { unit: 'kg', initial_stock: '20', selling_price: '5' },
    },
  });
  return { honey, linen, barcode };
}

/** Fiche du miel : stock commun en kg, formats qui puisent, seuil et prix par kg, mouvement nommé. */
async function checkHoneySheet(page, ctx, honey, nested) {
  const { locale } = ctx;
  const s = (key, values) => fmt(locale, `articles.sheet.${key}`, values);
  const c = (key, values) => fmt(locale, `stock.common.${key}`, values);
  await goto(page, `/products/${honey.id}`, nested);
  const text = await mainText(page);
  const entryPrefix = fmt(locale, 'stock.levels.entry_for', { name: '\u0000' }).split('\u0000')[0];
  const purchase = after(s('price_per_unit', { price: '\u0000', unit: 'kg' }));
  // « , marge » : jamais sur un stock commun, dont le prix de vente par kg est une estimation pour la zakât.
  const marginPrefix = after(s('purchase_margin', { price: '\u0000', margin: '\u0001' })).split('\u0001')[0];
  const state = {
    headline: text.includes(c('quantity_unit', { unit: 'kg', quantity: '6' })) && text.includes(s('stock_pool_hint')),
    available: text.includes(s('drawing_available', { count: 1, quantity: '1' })) && text.includes(s('drawing_available', { count: 6, quantity: '6' })),
    noFormatEntry: await visible(page.getByRole('button', { name: entryPrefix })).count() === 0,
    threshold: text.includes(c('quantity_unit', { unit: 'kg', quantity: '10' })),
    purchase: text.includes(purchase),
    noMargin: !text.includes(marginPrefix),
    movement: text.includes(`${c('stock_pool')}, `) && !text.includes('~'),
  };
  report.check(Object.values(state).every(Boolean),
    `${ctx.label} : fiche — « 6 kg ${s('stock_pool_hint')} », « ${s('drawing_available', { count: 6, quantity: '6' })} », aucun « + Entrée » sur un format qui puise, seuil 10 kg, « …${purchase} » sans « ${marginPrefix.trim()} », mouvement « ${c('stock_pool')}, … » ${JSON.stringify(state)}`);
  await shot(page, ctx, 'fiche');
}

/** Action principale du miel : entrée rapide du stock commun, +2 kg. */
async function checkPoolEntry(page, ctx, honey) {
  const { locale } = ctx;
  await button(page, msg(locale, 'articles.sheet.stock_in')).first().click();
  const dialog = page.getByRole('dialog');
  await dialog.waitFor();
  const label = fmt(locale, 'stock.common.variant_label', { product: honey.name, format: msg(locale, 'stock.common.stock_pool') });
  const titled = flat(await dialog.innerText()).includes(label);
  await dialog.getByRole('textbox', { name: msg(locale, 'stock.quick.quantity') }).fill('2');
  await dialog.locator('button[type=submit]').click();
  await dialog.waitFor({ state: 'detached' });
  const pool = (await api(page, `products/${honey.id}/`)).stock_pool;
  report.check(titled && Number(pool.stock_quantity) === 8,
    `${ctx.label} : « ${msg(locale, 'articles.sheet.stock_in')} » ouvre l'entrée rapide de « ${label} », +2 → 8 kg ${JSON.stringify({ titled, stock: pool.stock_quantity })}`);
}

/** Fiche du lin (mixte) : format compté à part à côté du stock commun ; deux stocks → entrée complète. */
async function checkLinenSheet(page, ctx, linen, nested) {
  const { locale } = ctx;
  const s = (key, values) => fmt(locale, `articles.sheet.${key}`, values);
  await goto(page, `/products/${linen.id}`, nested);
  const text = await mainText(page);
  const entryFor = (format) => fmt(locale, 'stock.levels.entry_for', { name: fmt(locale, 'stock.common.variant_label', { product: linen.name, format }) });
  const state = {
    headline: text.includes(fmt(locale, 'stock.common.quantity_unit', { unit: 'kg', quantity: '20' }))
      && text.includes(s('stock_own_formats', { count: 1, quantity: '3' })),
    ownEntry: await visible(page.getByRole('button', { name: entryFor('Taille S'), exact: true })).count() >= 1,
    noDrawingEntry: await visible(page.getByRole('button', { name: entryFor('Coupon 4 kg'), exact: true })).count() === 0,
  };
  await button(page, s('stock_in')).first().click();
  state.fullEntry = await page.waitForURL(/\/stock\/entree$/, { timeout: 8000 }).then(() => true, () => false);
  report.check(Object.values(state).every(Boolean),
    `${ctx.label} : fiche mixte — « ${s('stock_own_formats', { count: 1, quantity: '3' })} », « + Entrée » sur Taille S seulement, « ${s('stock_in')} » → entrée complète ${JSON.stringify(state)}`);
}

/** Page Stock : la ligne du stock commun, ses formats, la recherche par un format, les mouvements. */
async function checkStockPage(page, ctx, honey, barcode, nested, before) {
  const { locale } = ctx;
  const summary = await api(page, 'stock/levels/summary/');
  const c = (key, values) => fmt(locale, `stock.common.${key}`, values);
  const l = (key, values) => fmt(locale, `stock.levels.${key}`, values);
  const levels = (await api(page, `stock/levels/?search=${encodeURIComponent(honey.name)}`)).results;
  await goto(page, `/stock?search=${encodeURIComponent(honey.name)}`, nested);
  const poolLabel = c('variant_label', { product: honey.name, format: c('stock_pool') });
  const text = await mainText(page);
  const tracked = flat(fmt(locale, 'stock.page.subtitle', { count: summary.formats, value: '\u0000' })).split('\u0000')[0];
  const state = {
    api: levels.length === 1 && levels[0].is_stock_pool && levels[0].drawing_formats.length === 2,
    formats: summary.formats - before.formats === 4 && summary.levels - before.levels === 3 && text.includes(tracked),
    row: await visible(page.getByRole('button', { name: l('entry_for', { name: poolLabel }), exact: true })).count() === 1,
    noDrawingRow: await visible(page.getByRole('button', { name: l('entry_for', { name: c('variant_label', { product: honey.name, format: 'Seau 4 kg' }) }), exact: true })).count() === 0,
    quantity: text.includes(c('quantity_unit', { unit: 'kg', quantity: '8' })) && text.includes(c('stock_pool')),
    drawing: text.includes(flat(l('drawing_format', { count: 2, format: 'Seau 4 kg', quantity: '2' })))
      && text.includes(flat(l('drawing_format', { count: 8, format: 'Pot 1 kg', quantity: '8' }))),
  };
  await shot(page, ctx, 'stock');
  await goto(page, `/stock?search=${barcode}`, nested);
  state.via = (await mainText(page)).includes(c('via', { format: 'Seau 4 kg' }));
  await goto(page, `/stock?tab=mouvements&product=${honey.id}`, nested);
  const movements = await mainText(page);
  state.movements = movements.includes(c('stock_pool')) && movements.includes(c('quantity_unit', { unit: 'kg', quantity: '+2' }));
  report.check(Object.values(state).every(Boolean),
    `${ctx.label} : Stock — une ligne « ${c('stock_pool')} » à 8 kg, « ${l('drawing_format', { count: 2, format: 'Seau 4 kg', quantity: '2' })} », code-barres du seau → « ${c('via', { format: 'Seau 4 kg' })} », mouvement « +2 kg », « ${tracked}… » (+4 formats, +3 lignes) ${JSON.stringify(state)}`);
}

/** Liste des articles : le stock d'un article en stock commun est en kg, sans les pièces d'un format compté à part. */
async function checkProductsList(page, ctx, honey, linen, nested) {
  const { locale } = ctx;
  const stamp = honey.name.split(' ').pop();
  const listed = (await api(page, `products/?search=${stamp}`)).results;
  const unitOf = (p) => listed.find((l) => l.id === p.id);
  await goto(page, `/products?search=${stamp}`, nested);
  await visible(page.locator('main').getByText(linen.name)).first().waitFor();
  const text = await mainText(page);
  const kg = (quantity) => fmt(locale, 'stock.common.quantity_unit', { unit: 'kg', quantity });
  const state = {
    api: unitOf(honey)?.stock_unit === 'kg' && Number(unitOf(linen)?.total_stock) === 20,
    honey: text.includes(kg('8')),
    linen: text.includes(kg('20')) && !/(^|\s)23(\s|$)/.test(text),
  };
  report.check(Object.values(state).every(Boolean),
    `${ctx.label} : liste des articles — « ${kg('8')} » (miel), « ${kg('20')} » (lin, jamais 23) ${JSON.stringify(state)}`);
}

/** Accueil : stock commun négatif, une seule fois dans « Stock faible », en kg et nommé. */
async function checkDashboard(page, ctx, honey, nested) {
  const { locale } = ctx;
  const c = (key, values) => fmt(locale, `stock.common.${key}`, values);
  const listed = (await api(page, 'dashboard/today/')).low_stock_products.items.filter((p) => p.id === honey.id);
  await goto(page, '/dashboard', nested);
  const links = visible(page.locator(`a[href="/products/${honey.id}"]`));
  const count = await links.count();
  const row = count === 1 ? flat(await links.first().locator('..').innerText()) : '';
  const quantity = c('stock_quantity', { kind: 'bulk', count: -12, quantity: '−12', unit: 'kg', format: '' });
  const state = {
    api: listed.length === 1 && listed[0].is_stock_pool,
    once: count === 1,
    named: row.includes(c('stock_pool')),
    kg: row.includes(fmt(locale, 'dashboard.low_stock.negative', { qty: quantity })),
  };
  report.check(Object.values(state).every(Boolean),
    `${ctx.label} : accueil — stock commun à −12 kg une seule fois dans « ${msg(locale, 'dashboard.low_stock.title')} », « ${c('stock_pool')} », « ${quantity} » ${JSON.stringify(state)}`);
  await shot(page, ctx, 'accueil');
}

/** Nouvelle commande (stock commun à 8 kg) : les 2 formats du miel, disponibles « environ », jamais le stock commun. */
async function checkOrderPicker(page, ctx, honey, nested) {
  const { locale } = ctx;
  const p = (key, values) => fmt(locale, `orders.picker.${key}`, values);
  await goto(page, '/orders/new', nested);
  if (ctx.viewport.mobile) await button(page, p('product_trigger_title', { kind: 'both' })).first().click();
  await visible(page.locator('input[inputmode=search]')).first().fill(honey.name);
  await visible(page.getByRole('button', { name: p('add_aria', { name: honey.name }), exact: true })).first().click();
  // Mobile : vue des formats (« 2 formats ») ; desktop : formats dépliés sous la ligne (« 2 formats · Rupture »).
  const count = p(ctx.viewport.mobile ? 'variant_count' : 'variant_formats', { count: 2 });
  await visible(page.getByRole('button', { name: /Pot 1 kg/ })).first().waitFor({ timeout: 8000 }).catch(() => {});
  const scope = ctx.viewport.mobile ? page.getByRole('dialog') : page.locator('main');
  const text = flat(await scope.first().innerText());
  const state = { formats: text.includes(count) };
  state.noPool = !text.includes(msg(locale, 'stock.common.stock_pool')) && !text.includes('~')
    && text.includes('Seau 4 kg') && text.includes('Pot 1 kg');
  const about = (n) => flat(p('stock_label', { estimated: 'yes', count: n, qty: String(n) }));
  state.estimated = text.includes(about(2)) && text.includes(about(8));
  report.check(Object.values(state).every(Boolean),
    `${ctx.label} : nouvelle commande — « ${count} » (Seau 4 kg « ${about(2)} », Pot 1 kg « ${about(8)} »), jamais le stock commun ${JSON.stringify(state)}`);
}

/** Page publique (aperçu administrateur) : le miel au prix de son premier format, sans stock commun. */
async function checkPublicPage(page, ctx, honey, nested, cleanup) {
  const current = await api(page, 'public-page/');
  const slug = current.exists ? current.page.slug
    : (await api(page, 'public-page/', { method: 'POST', data: { slug: current.suggested_slug } })).slug;
  const item = await api(page, 'public-page/catalog/', { method: 'POST', data: { product: honey.id, show_price: true } });
  cleanup.catalog.push(item.id);
  await goto(page, `/boutique/${slug}?preview=1`, nested);
  const card = visible(page.locator('[data-public-page] li, [data-public-page] article').filter({ hasText: honey.name })).first();
  const shown = await card.waitFor({ timeout: 8000 }).then(() => true, () => false);
  const text = shown ? flat(await card.innerText()) : '';
  const state = {
    shown,
    formatPrice: /\b50\b/.test(text) && !/\b12\b/.test(text),
    noPool: !(await mainText(page)).includes(msg('fr', 'stock.common.stock_pool')) && !text.includes('~'),
  };
  report.check(Object.values(state).every(Boolean),
    `${ctx.label} : page publique (aperçu) — le miel au prix de son premier format (50), jamais le stock commun ${JSON.stringify(state)}`);
}

async function run(page, ctx, nested, cleanup) {
  try {
    const before = await api(page, 'stock/levels/summary/');
    const { honey, linen, barcode } = await createArticles(page, Date.now());
    cleanup.products.push(honey.id, linen.id);
    await checkHoneySheet(page, ctx, honey, nested);
    await checkPoolEntry(page, ctx, honey);
    await checkLinenSheet(page, ctx, linen, nested);
    await checkStockPage(page, ctx, honey, barcode, nested, before);
    await checkProductsList(page, ctx, honey, linen, nested);
    await checkOrderPicker(page, ctx, honey, nested);
    const seau = honey.variants.find((v) => v.packaging_name === 'Seau 4 kg');
    const order = await api(page, 'orders/', { method: 'POST', data: { items: [{ variant: seau.id, quantity: 5 }] } });
    cleanup.orders.push(order.id);
    await checkDashboard(page, ctx, honey, nested);
    await checkPublicPage(page, ctx, honey, nested, cleanup);
  } catch (error) {
    report.check(false, `${ctx.label} : parcours interrompu — ${error.message.split('\n').slice(0, process.env.DEBUG ? 6 : 1).join('\n')}`);
    await shot(page, ctx, 'interrompu');
  }
}

async function clean(page, cleanup) {
  for (const id of cleanup.orders) await api(page, `orders/${id}/status/`, { method: 'POST', data: { status: 'cancelled' } }).catch(() => {});
  for (const id of cleanup.catalog) await api(page, `public-page/catalog/${id}/`, { method: 'DELETE' }).catch(() => {});
  await deactivate(page, cleanup.products);
}

const browser = await launch();
try {
  for (const viewport of VIEWPORTS) {
    const { ctx, page, watch, setLocale, setTheme } = await openSession(browser, viewport);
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
        const cleanup = { products: [], orders: [], catalog: [] };
        await run(page, { label, viewport, locale, theme }, nested, cleanup);
        await clean(page, cleanup);
        const problems = [...watch.problems.slice(before), ...nested.map((n) => `imbriqué : ${n}`)];
        report.check(problems.length === 0, `${label} : console propre, aucun élément imbriqué${problems.map((p) => `\n      ${p}`).join('')}`);
      }
    }
    await ctx.close();
  }
} finally {
  await browser.close();
}
report.finish();
