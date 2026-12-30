import { ApiError } from '@/lib/api-client';
import { billingErrorCode } from '@/lib/hooks/useBilling';

/** Champ de la demande de suppression à signaler, et sa clé dans `settings.data.deletion.errors`. */
interface DeletionRefusal {
  field: 'shop_name' | 'password' | 'waived_until' | 'root';
  message: string;
}

const CODES: Partial<Record<string, string>> = {
  deletion_disabled: 'disabled',
  deletion_in_progress: 'in_progress',
  subscription_active: 'subscription_active',
  shop_busy: 'shop_busy',
  too_many_attempts: 'too_many_attempts',
};
const STATUSES: Partial<Record<number, string>> = { 403: 'owner_only', 429: 'too_many_attempts', 503: 'unavailable' };

/** Refus du serveur → champs à signaler ; jamais son message brut. */
export function deletionRefusal(error: unknown): DeletionRefusal[] {
  if (!(error instanceof ApiError)) return [{ field: 'root', message: 'request_failed' }];
  if (error.status === 400 && typeof error.data === 'object' && error.data !== null) {
    const fields = (error.data as { errors?: Record<string, unknown> }).errors ?? {};
    const wrong: DeletionRefusal[] = [];
    // Le dernier signalé prend le focus : le nom, premier des deux champs dans la fenêtre.
    if (fields.password) wrong.push({ field: 'password', message: 'password_wrong' });
    if (fields.shop_name) wrong.push({ field: 'shop_name', message: 'shop_name_wrong' });
    if (wrong.length) return wrong;
  }
  const code = billingErrorCode(error) ?? '';
  if (code === 'waiver_required') return [{ field: 'waived_until', message: 'waiver_changed' }];
  return [{ field: 'root', message: CODES[code] ?? STATUSES[error.status] ?? 'request_failed' }];
}
