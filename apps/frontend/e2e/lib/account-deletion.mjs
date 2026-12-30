/**
 * Serveur simulé de la suppression de son propre compte, pour audit-account-deletion. La demande et
 * l'annulation sont interceptées : rien n'atteint l'API.
 */
const DAY = 86_400_000;
const DELETION = /\/api\/proxy\/auth\/me\/deletion\/?$/;
const CANCEL = /\/api\/proxy\/auth\/me\/deletion\/cancel\/?$/;
const ANY_DELETION = /\/api\/proxy\/(auth\/me|shop)\/deletion.*/;
const ME = /\/api\/proxy\/auth\/me\/?(\?.*)?$/;

export const DUE = new Date(Date.now() + 7 * DAY).toISOString();

export function deletion(extra = {}) {
  return { status: 'scheduled', created_at: new Date().toISOString(), due_at: DUE, overdue: false, ...extra };
}

/** État de départ : suppression ouverte, membre non propriétaire, aucune demande. */
export const initial = () => ({
  enabled: true, blocked: null, deletion: null, refusal: null, cancelRefusal: null,
  suspended: false, requests: [], cancels: 0, unexpected: [],
});

export async function simulateAccountDeletion(ctx, state) {
  // Filet : toute écriture de suppression non prévue (compte ou boutique) est coupée et signalée.
  await ctx.route(ANY_DELETION, (route) => {
    if (route.request().method() === 'GET') return route.fallback();
    state.unexpected.push(route.request().url());
    return route.abort();
  });
  await ctx.route(ME, (route) => (state.suspended
    ? route.fulfill({ status: 403, json: { detail: 'Audit', code: 'staff_suspended_plan' } }) : route.fallback()));
  await ctx.route(DELETION, (route) => {
    if (route.request().method() === 'GET') {
      return route.fulfill({ json: { enabled: state.enabled, blocked: state.blocked, deletion: state.deletion } });
    }
    state.requests.push(route.request().postDataJSON());
    if (state.refusal) return route.fulfill(state.refusal);
    state.deletion = deletion();
    return route.fulfill({ status: 201, json: { deletion: state.deletion } });
  });
  await ctx.route(CANCEL, (route) => {
    state.cancels += 1;
    if (state.cancelRefusal) return route.fulfill(state.cancelRefusal);
    state.deletion = null;
    return route.fulfill({ json: { deletion: null } });
  });
}
