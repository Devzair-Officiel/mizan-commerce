'use client';

import { useTranslations } from 'next-intl';
import { Info } from 'lucide-react';
import type { DocumentEmailPrepare, QuotaWindow } from '@/lib/hooks/useDocumentEmails';
import { useFormatDateTime } from '@/lib/hooks/useFormat';
import { cn } from '@/lib/utils';

export const quotaLeft = (w: QuotaWindow) => Math.max(w.limit - w.used, 0);

/** Fenêtre épuisée en premier (le mois l'emporte : sa remise à zéro est la plus tardive), sinon `null`. */
export function quotaReached({ daily, monthly }: DocumentEmailPrepare['quota']) {
  if (!quotaLeft(monthly)) return { window: 'monthly' as const, resetsAt: monthly.resets_at };
  if (!quotaLeft(daily)) return { window: 'daily' as const, resetsAt: daily.resets_at };
  return null;
}

/** Envois restants aujourd'hui et ce mois-ci, lus avant l'envoi ; à zéro, l'heure de la remise à zéro (une attente : ambre). */
export function DocumentEmailQuota({ quota }: { quota: DocumentEmailPrepare['quota'] }) {
  const t = useTranslations('invoices.email.quota');
  const dateTime = useFormatDateTime();
  const reached = quotaReached(quota);
  return <div data-email-quota={reached ? 'reached' : 'left'} className={cn('flex items-start gap-2 rounded-2xl px-4 py-3 text-sm',
    reached ? 'border border-amber-600/30 bg-amber-500/10 text-amber-700 dark:text-amber-400' : 'bg-muted')}
    role={reached ? 'alert' : undefined}>
    <Info size={18} aria-hidden className={cn('mt-0.5 shrink-0', !reached && 'text-muted-foreground')} />
    <p>{reached
      ? t('reached', { window: reached.window, when: dateTime(reached.resetsAt) })
      : t('left', { daily: quotaLeft(quota.daily), monthly: quotaLeft(quota.monthly) })}</p>
  </div>;
}
