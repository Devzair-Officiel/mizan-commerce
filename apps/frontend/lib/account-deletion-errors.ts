import { ApiError } from '@/lib/api-client';
import { billingErrorCode } from '@/lib/hooks/useBilling';

/** Champ de la demande à signaler, et sa clé dans `profile.deletion.errors`. */
interface AccountDeletionRefusal {
  field: 'password' | 'root';
  message: string;
}

const CODES: Partial<Record<string, string>> = {
  deletion_disabled: 'disabled',
  deletion_in_progress: 'in_progress',
  owner_account: 'not_here',
  staff_account: 'not_here',
  no_shop: 'not_here',
};

/** Refus du serveur → champ à signaler ; jamais son message brut. */
export function accountDeletionRefusal(error: unknown): AccountDeletionRefusal {
  if (!(error instanceof ApiError)) return { field: 'root', message: 'request_failed' };
  if (error.status === 429) return { field: 'root', message: 'too_many_attempts' };
  if (error.status === 400 && typeof error.data === 'object' && error.data !== null
    && (error.data as { errors?: Record<string, unknown> }).errors?.password) return { field: 'password', message: 'password_wrong' };
  return { field: 'root', message: CODES[billingErrorCode(error) ?? ''] ?? 'request_failed' };
}
