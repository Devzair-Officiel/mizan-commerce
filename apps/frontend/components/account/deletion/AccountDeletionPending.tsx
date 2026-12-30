import { useTranslations } from 'next-intl';
import { Loader2 } from 'lucide-react';
import { Button } from '@/components/ui/button';
import type { AccountDeletion, AccountDeletionState } from '@/lib/hooks/useAccountDeletion';
import { useFormatDate } from '@/lib/hooks/useFormat';

interface AccountDeletionPendingProps {
  deletion: AccountDeletion;
  blocked: AccountDeletionState['blocked'];
  busy: boolean;
  /** Dernière annulation en échec. */
  failed: boolean;
  onCancel: () => void;
}

/** Demande en cours : date (heure de l'appareil, un membre suspendu ne lit pas sa boutique), délai, annulation. */
export function AccountDeletionPending({ deletion, blocked, busy, failed, onCancel }: AccountDeletionPendingProps) {
  const t = useTranslations('profile.deletion');
  const formatDate = useFormatDate();
  const scheduled = deletion.status === 'scheduled';
  const title = !scheduled ? 'running' : deletion.overdue ? 'overdue' : 'scheduled';
  return (
    <div data-account-deletion-pending={title} className="flex flex-col gap-3 text-sm text-foreground">
      <p role="status" className="font-semibold">
        {t(`pending.${title}`, { date: formatDate(deletion.due_at, { dateStyle: 'long', timeStyle: 'short' }) })}
      </p>
      {/* Retiré de l'équipe entre-temps : plus de propriétaire à évoquer. */}
      {scheduled && !blocked && <p className="text-muted-foreground">{t('pending.hint')}</p>}
      {scheduled && blocked === 'owner_account' && <p>{t('pending.now_owner')}</p>}
      {scheduled && failed && <p role="alert" className="text-red-700 dark:text-red-400">{t('cancel_failed')}</p>}
      {scheduled && (
        <Button type="button" onClick={onCancel} disabled={busy} aria-busy={busy} className="h-12 px-4 sm:self-start lg:h-11">
          {busy && <Loader2 size={16} className="animate-spin" aria-hidden />}
          {t('cancel_cta')}
        </Button>
      )}
    </div>
  );
}
