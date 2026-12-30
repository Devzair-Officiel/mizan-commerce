'use client';

import { useState } from 'react';
import { useTranslations } from 'next-intl';
import { Button } from '@/components/ui/button';
import { SectionCard } from '@/components/ui/SectionCard';
import { useAccountDeletion, useCancelAccountDeletion } from '@/lib/hooks/useAccountDeletion';
import { billingErrorCode } from '@/lib/hooks/useBilling';
import { AccountDeletionBlocked, type AccountDeletionBlock } from './AccountDeletionBlocked';
import { AccountDeletionDialog } from './AccountDeletionDialog';
import { AccountDeletionPending } from './AccountDeletionPending';

/**
 * « Supprimer mon compte » : la demande, celle en cours, ou la raison qui l'empêche. Affichée dans
 * « Mon profil » et sur l'écran « Accès suspendu », sans notifications : tout est dit dans la carte.
 */
export function AccountDeletionCard() {
  const t = useTranslations('profile.deletion');
  const [open, setOpen] = useState(false);
  const { data: state, isError } = useAccountDeletion();
  const cancel = useCancelAccountDeletion();
  const deletion = state?.deletion ?? null;
  const block: AccountDeletionBlock | null = !state || deletion ? null : state.blocked ?? (state.enabled ? null : 'disabled');
  const available = !!state && !deletion && !block;
  // État relu après un refus : la fenêtre se ferme, et ne se rouvre pas d'elle-même ensuite.
  if (open && !available) setOpen(false);
  const late = billingErrorCode(cancel.error) === 'nothing_to_cancel';

  return (
    <div data-account-deletion>
      <SectionCard title={t('title')}>
        <div className="flex flex-col gap-3 p-5">
          {!state && !isError && <div className="h-11 animate-pulse rounded-xl bg-muted" />}
          {!state && isError && <p role="alert" className="text-sm text-destructive">{t('load_failed')}</p>}
          {deletion && (
            <AccountDeletionPending deletion={deletion} blocked={state?.blocked ?? null} busy={cancel.isPending}
              failed={cancel.isError && !late} onCancel={() => cancel.mutate()} />
          )}
          {block && <AccountDeletionBlocked block={block} />}
          {!deletion && cancel.isSuccess && <p role="status" className="text-sm font-medium text-foreground">{t('cancelled')}</p>}
          {late && <p role="alert" className="text-sm text-foreground">{t('nothing_to_cancel')}</p>}
          {available && (
            <>
              <p className="text-sm text-muted-foreground">{t('description')}</p>
              <Button type="button" variant="destructive" onClick={() => setOpen(true)} className="h-12 px-4 sm:self-start lg:h-11">
                {t('open')}
              </Button>
            </>
          )}
        </div>
      </SectionCard>
      {open && available && <AccountDeletionDialog onClose={() => setOpen(false)} />}
    </div>
  );
}
