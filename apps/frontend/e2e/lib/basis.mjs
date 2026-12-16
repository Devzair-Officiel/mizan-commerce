/**
 * Fiche Fondement « Comment estimer ce prix ? » (référentiel, D5), ouverte depuis le prix de vente
 * estimé du stock commun : formulaire d'article et feuille « Passer au stock commun ».
 */
import { fmt, msg } from './messages.mjs';
import { focusReached } from './wait.mjs';

const visible = (locator) => locator.first().waitFor({ state: 'visible', timeout: 5000 }).then(() => true, () => false);
const hidden = (locator) => locator.waitFor({ state: 'hidden', timeout: 5000 }).then(() => true, () => false);
const count = (scope, text) => scope.getByText(text, { exact: true }).count();

/**
 * Le lien ouvre la fiche au clavier (focus dans la fiche) : retour vers la fiche Stock, mention
 * « Estimation… », deux avis à égalité sans « Votre choix », rien ne déborde ; Échap ferme la fiche
 * seule (`outer`, la feuille d'où elle s'ouvre, reste ouverte) et rend le focus au lien.
 */
export async function checkEstimateSheet(page, locale, link, outer = null) {
  const t = (key) => msg(locale, `zakat.basis.${key}`);
  await link.focus();
  await page.keyboard.press('Enter');
  const sheet = page.getByRole('dialog', { name: t('topic.stock_price.title'), exact: true });
  const opened = await visible(sheet);
  const back = fmt(locale, 'zakat.basis.back_to', { name: t('topic.stock.name') });
  const state = {
    opened,
    focusInside: opened && await sheet.evaluate((el) => el.contains(document.activeElement)),
    back: opened && await sheet.getByRole('button', { name: back, exact: true }).count() === 1,
    estimate: opened && await count(sheet, t('topic.stock_price.detail')) === 1,
    opinions: opened && await count(sheet, t('opinion.stock_price.as_sold.title')) === 1
      && await count(sheet, t('opinion.stock_price.wholesale.title')) === 1,
    noChoice: opened && await count(sheet, t('your_choice')) === 0,
    fits: opened && await sheet.evaluate((el) => [...el.querySelectorAll('div')].every((d) => d.scrollWidth <= d.clientWidth + 1)),
  };
  await page.keyboard.press('Escape');
  state.closed = await hidden(sheet);
  if (outer) state.outerOpen = await outer.isVisible();
  state.focusBack = state.closed && await focusReached(link);
  return state;
}
