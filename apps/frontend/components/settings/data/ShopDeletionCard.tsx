'use client';

import { useState } from 'react';
import { useTranslations } from 'next-intl';
import { Trash2 } from 'lucide-react';
import { SettingsCard } from '@/components/settings/SettingsCard';
import { Button } from '@/components/ui/button';
import { useShopDeletion } from '@/lib/hooks/useShopDeletion';
import { useSubscription } from '@/lib/hooks/useSubscription';
import { ShopDeletionBlocked, type DeletionBlock } from './ShopDeletionBlocked';
import { ShopDeletionDialog } from './ShopDeletionDialog';

const EFFECTS = ['data', 'accounts', 'invoices'] as const;

/** « Supprimer ma boutique » : conséquences, puis la demande ou la raison qui l'empêche. */
export function ShopDeletionCard({ onExport }: { onExport: () => void }) {
  const t = useTranslations('settings.data.deletion');
  const [open, setOpen] = useState(false);
  const { data: state, isError } = useShopDeletion();
  const { data: subscription } = useSubscription();
  const block: DeletionBlock | null = !state ? null
    : state.deletion ? 'pending'
      : !state.enabled ? 'disabled'
        : state.subscription?.blocked ? 'subscription' : null;
  const available = !!state && !block;
  // État relu après un refus : la fenêtre se ferme, et ne se rouvre pas d'elle-même ensuite.
  if (open && !available) setOpen(false);
  const effects = subscription?.has_billing_customer ? [...EFFECTS, 'receipts' as const] : EFFECTS;

  return (
    <SettingsCard icon={Trash2} title={t('title')}>
      <p className="text-sm text-foreground">{t('description')}</p>
      <ul className="flex list-disc flex-col gap-1.5 ps-5 text-sm text-muted-foreground" data-deletion-effects>
        {effects.map((effect) => <li key={effect}>{t(`effects.${effect}`)}</li>)}
      </ul>
      {!state && !isError && <div className="h-11 animate-pulse rounded-xl bg-muted" />}
      {!state && isError && <p role="alert" className="text-sm text-destructive">{t('load_failed')}</p>}
      {state && block && <ShopDeletionBlocked block={block} deletion={state.deletion} />}
      {available && (
        <Button type="button" variant="destructive" onClick={() => setOpen(true)} className="h-11 px-4 sm:self-start">
          {t('open')}
        </Button>
      )}
      {open && available && (
        <ShopDeletionDialog paidUntil={state.subscription?.paid_until ?? null} onClose={() => setOpen(false)}
          onExport={() => { setOpen(false); onExport(); }} />
      )}
    </SettingsCard>
  );
}
