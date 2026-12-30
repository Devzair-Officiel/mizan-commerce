/**
 * Serveur simulé de la suppression de boutique, pour audit-shop-deletion. Toutes les routes qui
 * écrivent (demande, annulation, facturation, membres) sont interceptées : rien n'atteint l'API.
 */
import { billing, routeBilling } from './billing.mjs';

const DAY = 86_400_000;
export const DELETION = /\/api\/proxy\/shop\/deletion\/?$/;
const CANCEL = /\/api\/proxy\/shop\/deletion\/cancel\/?$/;
const EXPORTS = /\/api\/proxy\/shop\/data-exports\/?$/;
const CURRENT = /\/api\/proxy\/subscriptions\/current\/?(\?.*)?$/;
const MEMBERS = /\/api\/proxy\/shop\/members\/?$/;
const ANY_DELETION = /\/api\/proxy\/shop\/deletion/;

export const PAID_UNTIL = new Date(Date.now() + 40 * DAY).toISOString();

export function deletion(extra = {}) {
  return {
    status: 'scheduled', created_at: new Date().toISOString(), due_at: new Date(Date.now() + 7 * DAY).toISOString(),
    overdue: false, subscription_stopped: false, ...extra,
  };
}

/** État de départ : suppression ouverte, abonnement Stripe mensuel, aucune archive. */
export const initial = () => ({
  enabled: true, deletion: null, subscription: { blocked: false, paid_until: null }, archive: null,
  refusal: null, cancelRefusal: null, requests: [], cancels: 0, unexpected: [],
  mode: 'monthly', cancelAtEnd: false, posts: [], foreign: [], members: 0,
});

const archive = () => ({
  id: '00000000-0000-4000-8000-000000000001', status: 'completed', error_code: '', created_at: new Date().toISOString(),
  finished_at: new Date().toISOString(), expires_at: new Date(Date.now() + 2 * DAY).toISOString(),
  size_bytes: 1_000_000, file_count: 0, missing_files: 0,
});

export async function simulateDeletion(ctx, state) {
  // Filet : une adresse de suppression non prévue est coupée et signalée, jamais transmise.
  await ctx.route(ANY_DELETION, (route) => { state.unexpected.push(route.request().url()); return route.abort(); });
  await ctx.route(DELETION, (route) => {
    if (route.request().method() === 'GET') {
      return route.fulfill({ json: { enabled: state.enabled, deletion: state.deletion, subscription: state.deletion ? null : state.subscription } });
    }
    state.requests.push(route.request().postDataJSON());
    if (state.refusal) return route.fulfill(state.refusal);
    state.deletion = deletion();
    return route.fulfill({ status: 201, json: { deletion: state.deletion } });
  });
  await ctx.route(CANCEL, (route) => {
    state.cancels += 1;
    if (state.cancelRefusal) return route.fulfill(state.cancelRefusal);
    const stopped = state.deletion.subscription_stopped;
    state.deletion = null;
    return route.fulfill({ json: { subscription_stopped: stopped } });
  });
  await ctx.route(EXPORTS, (route) => (route.request().method() === 'GET'
    ? route.fulfill({ json: { request: state.archive ? archive() : null } }) : route.abort()));
  await ctx.route(MEMBERS, (route) => {
    if (route.request().method() === 'GET') return route.fallback();
    state.members += 1;
    return route.fulfill({ status: 409, json: { detail: 'Audit', code: 'shop_deletion_pending' } });
  });
  await ctx.route(CURRENT, async (route) => {
    try {
      const response = await route.fetch();
      await route.fulfill({ response, json: billing(await response.json(), state) });
    } catch { /* Fermeture du contexte pendant une requête. */ }
  });
  await routeBilling(ctx, state);
}
