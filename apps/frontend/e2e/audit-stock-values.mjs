/**
 * Audit de cohérence des valeurs du stock (stock commun, lot 4b), dans la boutique réservée
 * « Boutique Audit Valeurs » (aucun autre article : les totaux sont ceux de l'audit seul), en smoke
 * (1440 fr clair, 360 ar sombre). Exemple de référence de la spécification du stock commun, créé par l'API :
 *  - A : stock commun de 87,250 kg, prix de vente 11,50 €/kg, prix d'achat 8,00 €/kg (format Seau 5 kg) ;
 *  - B : 10 pièces, prix de vente 30,00 €, prix d'achat 12,00 €.
 * Vente 1003,375 + 300 = 1303,375 → 1303,38 ; achat 698,00 + 120,00 = 818,00. Mêmes montants, au centime :
 *  - page Stock : carte « Valeur du stock », sous-titre et, à 1440px, colonne Valeur de chaque ligne ;
 *  - fiche article : valeur d'achat ;
 *  - zakat, étape Stock : montants des deux valorisations (à 1440px ; replié à 360px une fois le choix fait),
 *    lignes et total du tableau (vente, puis achat).
 * La valeur de vente n'est affichée que par la zakat (ni la page Stock ni la fiche n'en ont).
 * Puis le demi-centime : C, stock commun de 47,765 kg à 17,00 €/kg (vente et achat) = 812,005 → 812,01
 * partout ; totaux 2115,38 (vente) et 1630,01 (achat).
 * Un écran qui arrondit autrement fait échouer la vérification, avec les montants lus : à signaler, pas à
 * corriger ici. Nettoyage : articles désactivés, fiches de zakat supprimées.
 * Zakat (12e) : accord donné par l'API au début, retiré à la fin (le retrait efface profil et fiches).
 */
import { BASE, VALUES_EMAIL, VIEWPORTS, createReport, inMatrix, launch, openSession } from './lib/session.mjs';
import { fmt, msg } from './lib/messages.mjs';
import { allResults, api, deactivate } from './lib/products.mjs';

const report = createReport();
const CALCS = 'zakat/calculations/';
const CONSENT = 'zakat/consent/';
const CHOICES = {
  calendar: 'hijri', nisab_method: 'silver', nisab_unit_price: '1000.00',
  stock_valuation: 'sale', receivables_mode: 'yearly', debts_mode: 'all',
};
const visible = (locator) => locator.filter({ visible: true });
/** Texte lisible : sans marques de direction ni isolats, espaces insécables ramenées à l'espace. */
const flat = (text) => text.replace(/[؜‎‏⁦-⁩]/g, '').replace(/[  ]/g, ' ').replace(/\s+/g, ' ').trim();
const textOf = async (locator) => (await locator.count() ? flat(await locator.first().innerText()) : '');
const isoDay = (offset) => new Date(Date.now() + offset * 86_400_000).toISOString().slice(0, 10);

/** Montant tel que l'app le formate (formatMoney : symbole court, 2 décimales, chiffres latins en arabe). */
const moneyIn = (page, locale) => async (value) => flat(await page.evaluate(([l, v]) => new Intl.NumberFormat(l === 'ar' ? 'ar-u-nu-latn' : l, {
  style: 'currency', currency: 'EUR', currencyDisplay: 'narrowSymbol', minimumFractionDigits: 2, maximumFractionDigits: 2,
}).format(v), [locale, value]));

/** Quantité telle que l'app l'affiche (3 décimales au plus, chiffres latins en arabe). */
const quantityIn = (page, locale) => async (value) => flat(await page.evaluate(([l, v]) => new Intl.NumberFormat(l === 'ar' ? 'ar-u-nu-latn' : l, {
  maximumFractionDigits: 3,
}).format(v), [locale, value]));

/** Stock commun et son seul format qui y puise ; prix de vente et d'achat par kg. */
const createPool = (page, name, { stock, selling, purchase, format, content }) => api(page, 'products/', {
  method: 'POST',
  data: {
    name, type: 'product', description: '',
    variants: [{ packaging_name: format, unit: 'kg', base_quantity: content, uses_common_stock: true, selling_price: String(selling * content), is_active: true }],
    stock_pool: { unit: 'kg', initial_stock: stock, selling_price: selling.toFixed(2), purchase_price: purchase.toFixed(2) },
  },
});

/** Article à la pièce, un seul format, prix d'achat renseigné. */
const createPieces = (page, name, { stock, selling, purchase }) => api(page, 'products/', {
  method: 'POST',
  data: {
    name, type: 'product', description: '', initial_stock: stock,
    variant: { packaging_name: 'Par défaut', base_quantity: '1', unit: 'piece', selling_price: selling, purchase_price: purchase },
  },
});

async function goto(page, path) {
  await page.goto(`${BASE}${path}`);
  await page.waitForLoadState('networkidle');
}

/** Boutique réservée : repart sans article ni fiche de zakat (reste d'un audit interrompu lancé avec --no-deps). */
async function clearShop(page) {
  const products = await allResults(page, 'products/');
  await deactivate(page, products.filter((p) => p.is_active).map((p) => p.id));
  for (const calc of (await api(page, CALCS)).results) await api(page, `${CALCS}${calc.id}/`, { method: 'DELETE' });
}

/**
 * Page Stock : carte « Valeur du stock », sous-titre « N formats suivis, valeur d'achat … » et, à 1440px,
 * colonne Valeur des lignes (`rows` : nom de l'article → valeur d'achat attendue).
 */
async function checkStockPage(page, ctx, money, { total, rows }) {
  const { locale } = ctx;
  const summary = await api(page, 'stock/levels/summary/');
  await goto(page, '/stock');
  const card = await textOf(visible(page.locator('button[aria-pressed]').filter({ hasText: msg(locale, 'stock.stats.value_label') })));
  const expected = await money(total);
  const subtitle = flat(fmt(locale, 'stock.page.subtitle', { count: summary.formats, value: expected }));
  const state = { api: summary.purchase_value, card: card.includes(expected), subtitle: (await textOf(page.locator('main'))).includes(subtitle) };
  const read = {};
  if (!ctx.viewport.mobile) {
    for (const [name, value] of Object.entries(rows)) {
      const row = await textOf(visible(page.locator('main tr').filter({ hasText: name })));
      read[name] = row;
      state[`ligne ${name}`] = row.includes(await money(value));
    }
  }
  const ok = summary.purchase_value === total && Object.entries(state).every(([k, v]) => k === 'api' || v);
  report.check(ok, `${ctx.label} : page Stock — « ${msg(locale, 'stock.stats.value_label')} » ${expected}, « ${subtitle} »${ctx.viewport.mobile ? '' : `, colonne Valeur ${Object.values(rows).join(' / ')}`} ${JSON.stringify(ok ? state : { ...state, card, read })}`);
}

/** Fiche article : valeur d'achat, au centime. */
async function checkSheet(page, ctx, money, product, value) {
  const { locale } = ctx;
  const api_ = (await api(page, `products/${product.id}/`)).purchase_value;
  await goto(page, `/products/${product.id}`);
  const label = msg(locale, 'articles.sheet.purchase_value');
  const row = await textOf(visible(page.locator('main dl > div').filter({ hasText: label })));
  const expected = await money(value);
  report.check(api_ === value && row.includes(expected),
    `${ctx.label} : fiche « ${product.name} » — ${label} ${expected} ${JSON.stringify({ api: api_, lu: row })}`);
}

/**
 * Zakat, étape Stock, pour une valorisation : les deux montants proposés, puis les lignes et le total du
 * tableau (`lines` : nom de l'article → valeur attendue pour cette valorisation). La ligne d'un stock
 * commun (`pool` : son nom et sa quantité) s'appelle « Stock commun » et donne sa quantité en kg.
 */
async function checkZakatStep(page, ctx, money, calc, { valuation, sale, purchase, lines, pool }) {
  const { locale } = ctx;
  const sources = await api(page, 'zakat/sources/');
  await goto(page, `/zakat/${calc.id}?etape=3`);
  await visible(page.locator('main').getByText(Object.keys(lines)[0])).first().waitFor();
  const main = await textOf(page.locator('main'));
  const [saleShown, purchaseShown] = [await money(sale), await money(purchase)];
  const total = valuation === 'sale' ? saleShown : purchaseShown;
  const totalLabel = flat(fmt(locale, 'zakat.steps.stock.total', { count: sources.active_formats_count }));
  const totalRow = await textOf(visible(page.locator('main tr, main li').filter({ hasText: totalLabel })));
  const state = {
    api: sources.stock_sale_value === sale && sources.stock_purchase_value === purchase,
    // Mobile : le choix fait se replie (« Votre choix … Modifier ») ; le tableau et la base provisoire donnent le montant retenu.
    choices: ctx.viewport.mobile ? main.includes(total) : main.includes(saleShown) && main.includes(purchaseShown),
    total: totalRow.includes(total),
  };
  const read = { total: totalRow };
  for (const [name, value] of Object.entries(lines)) {
    const row = await textOf(visible(page.locator('main tr, main li').filter({ hasText: name })));
    read[name] = row;
    state[`ligne ${name}`] = row.includes(await money(value));
  }
  const poolQuantity = flat(fmt(locale, 'stock.common.quantity_unit', { unit: 'kg', quantity: await quantityIn(page, locale)(pool.quantity) }));
  state.pool = read[pool.name].includes(msg(locale, 'stock.common.stock_pool')) && read[pool.name].includes(poolQuantity);
  const ok = Object.values(state).every(Boolean);
  report.check(ok, `${ctx.label} : zakat (${valuation === 'sale' ? 'prix de vente' : "prix d'achat"}) — vente ${saleShown}, achat ${purchaseShown}, lignes ${Object.values(lines).join(' / ')}, total ${total}, stock commun « ${msg(locale, 'stock.common.stock_pool')} » ${poolQuantity} ${JSON.stringify(ok ? state : { ...state, sources: { sale: sources.stock_sale_value, purchase: sources.stock_purchase_value }, read })}`);
}

/** Les deux valorisations de la zakat : la fiche, suivie tant que le jour J n'est pas passé, relit le stock à chaque modification. */
async function checkZakat(page, ctx, money, calc, { sale, purchase, saleLines, purchaseLines, pool }) {
  let current = await api(page, `${CALCS}${calc.id}/`, { method: 'PATCH', data: { version: calc.version, choices: { ...CHOICES, stock_valuation: 'sale' } } });
  await checkZakatStep(page, ctx, money, current, { valuation: 'sale', sale, purchase, lines: saleLines, pool });
  current = await api(page, `${CALCS}${calc.id}/`, { method: 'PATCH', data: { version: current.version, choices: { ...CHOICES, stock_valuation: 'purchase' } } });
  await checkZakatStep(page, ctx, money, current, { valuation: 'purchase', sale, purchase, lines: purchaseLines, pool });
  return current;
}

async function run(page, ctx, created) {
  const money = moneyIn(page, ctx.locale);
  const stamp = String(Date.now()).slice(-6);
  const names = { a: `Valeurs miel ${stamp}`, b: `Valeurs panier ${stamp}`, c: `Valeurs olives ${stamp}` };
  await clearShop(page);
  await api(page, 'zakat/profile/', { method: 'PATCH', data: { hawl_date: isoDay(30), ...CHOICES } });
  const a = await createPool(page, names.a, { stock: '87.250', selling: 11.5, purchase: 8, format: 'Seau 5 kg', content: 5 });
  const b = await createPieces(page, names.b, { stock: '10', selling: '30.00', purchase: '12.00' });
  created.push(a.id, b.id);
  // Jour J dans un mois : la fiche suit le stock de la boutique ; étapes 1 et 2 validées, l'étape Stock s'ouvre.
  let calc = await api(page, CALCS, { method: 'POST', data: { choices: CHOICES, reference_date: isoDay(30), current_step: 2 } });

  await checkStockPage(page, ctx, money, { total: '818.00', rows: { [names.a]: '698.00', [names.b]: '120.00' } });
  await checkSheet(page, ctx, money, a, '698.00');
  await checkSheet(page, ctx, money, b, '120.00');
  calc = await checkZakat(page, ctx, money, calc, {
    sale: '1303.38', purchase: '818.00',
    saleLines: { [names.a]: '1003.38', [names.b]: '300.00' }, purchaseLines: { [names.a]: '698.00', [names.b]: '120.00' },
    pool: { name: names.a, quantity: 87.25 },
  });

  // Demi-centime : 47,765 kg × 17,00 = 812,005 → 812,01.
  const c = await createPool(page, names.c, { stock: '47.765', selling: 17, purchase: 17, format: 'Pot 1 kg', content: 1 });
  created.push(c.id);
  await checkStockPage(page, ctx, money, { total: '1630.01', rows: { [names.c]: '812.01' } });
  await checkSheet(page, ctx, money, c, '812.01');
  await checkZakat(page, ctx, money, calc, {
    sale: '2115.38', purchase: '1630.01', saleLines: { [names.c]: '812.01' }, purchaseLines: { [names.c]: '812.01' },
    pool: { name: names.c, quantity: 47.765 },
  });
}

const browser = await launch();
try {
  for (const viewport of VIEWPORTS) {
    const { ctx, page, watch, setLocale, setTheme } = await openSession(browser, viewport, { email: VALUES_EMAIL });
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
        const created = [];
        try {
          await run(page, { label, viewport, locale, theme }, created);
        } catch (error) {
          report.check(false, `${label} : parcours interrompu (${page.url()}) — ${error.message.split('\n').slice(0, process.env.DEBUG ? 6 : 1).join('\n')}`);
          await page.screenshot({ path: `results/stock-values-interrompu-${viewport.name}-${locale}-${theme}.png`, fullPage: true });
        } finally {
          await deactivate(page, created).catch(() => {});
          for (const calc of (await api(page, CALCS)).results) await api(page, `${CALCS}${calc.id}/`, { method: 'DELETE' }).catch(() => {});
        }
        const problems = watch.problems.slice(before);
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
