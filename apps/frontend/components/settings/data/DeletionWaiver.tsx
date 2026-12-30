import { useTranslations } from 'next-intl';
import { useFormatShopDate } from '@/lib/hooks/useFormat';

interface DeletionWaiverProps {
  paidUntil: string;
  checked: boolean;
  error?: string;
  onChange: (checked: boolean) => void;
}

/** Abonnement résilié mais encore payé : renonciation expresse, sans remboursement (CGV, §11). */
export function DeletionWaiver({ paidUntil, checked, error, onChange }: DeletionWaiverProps) {
  const t = useTranslations('settings.data.deletion');
  const formatDate = useFormatShopDate();
  const date = formatDate(paidUntil, { dateStyle: 'long' });
  return (
    <div data-deletion-waiver className="flex flex-col gap-2 rounded-xl border border-amber-500/30 bg-amber-500/5 px-4 py-3 text-sm text-foreground">
      <p>{t('waiver_text', { date })}</p>
      <label className="flex min-h-11 cursor-pointer items-center gap-3 font-medium">
        <input type="checkbox" name="waiver" checked={checked} onChange={(event) => onChange(event.target.checked)}
          aria-invalid={error ? true : undefined} aria-describedby={error ? 'deletion-waiver-error' : undefined}
          className="size-5 shrink-0 accent-primary" />
        {t('waiver_ack', { date })}
      </label>
      {error && <p id="deletion-waiver-error" role="alert" className="text-xs font-medium text-red-700 dark:text-red-400">{error}</p>}
    </div>
  );
}
