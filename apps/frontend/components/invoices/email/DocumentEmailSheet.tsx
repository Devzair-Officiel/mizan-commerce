'use client';

import { useId } from 'react';
import { useTranslations } from 'next-intl';
import { BottomSheet } from '@/components/ui/BottomSheet';
import { Button } from '@/components/ui/button';
import { Skeleton } from '@/components/ui/skeleton';
import { emailError, useDocumentEmailPrepare } from '@/lib/hooks/useDocumentEmails';
import { cn } from '@/lib/utils';
import { DocumentEmailForm } from './DocumentEmailForm';
import { quotaReached } from './DocumentEmailQuota';
import type { DocumentEmailSheetState } from './useDocumentEmailSheet';
import { useDocumentEmailSubmit } from './useDocumentEmailSubmit';

/** Document envoyé : identifiant et numéro (titre de la feuille). */
export interface EmailedDocument { id: string; number: string }

/**
 * Feuille « Envoyer par e-mail » d'une facture émise ou d'un devis envoyé, PDF joint par le serveur.
 * Montée à l'ouverture (clé d'idempotence tirée à ce moment), préremplie par `prepare` ; l'envoi reste
 * désactivé tant que les quotas ne sont pas lus, ou s'ils sont épuisés. Un refus s'affiche au-dessus des
 * boutons, toujours visibles : ambre pour une attente (quota, limite), rouge pour un envoi non confirmé.
 */
export function DocumentEmailSheet({ sheet, document }: { sheet: DocumentEmailSheetState; document: EmailedDocument }) {
  const t = useTranslations('invoices.email');
  const formId = useId();
  const prepare = useDocumentEmailPrepare(sheet.kind, document.id);
  const { submit, refusal, pending } = useDocumentEmailSubmit(sheet, document.id);
  const data = prepare.data;
  const close = () => { if (!pending) sheet.close(); };
  const failed = !data && prepare.isError;
  const notIssued = emailError(prepare.error).code === 'not_issued';

  const footer = <div className="flex flex-col gap-3">
    {refusal && <p role="alert" data-email-refusal className={cn('rounded-2xl border px-4 py-3 text-sm', refusal.waiting
      ? 'border-amber-600/30 bg-amber-500/10 text-amber-700 dark:text-amber-400'
      : 'border-red-600/30 bg-red-600/5 text-red-700 dark:text-red-400')}>{refusal.message}</p>}
    <div className="flex flex-col-reverse gap-3 sm:flex-row sm:justify-end">
      <Button type="button" variant="outline" className="h-11 rounded-full" disabled={pending} onClick={close}>{t('close')}</Button>
      <Button type="submit" form={formId} className="h-11 rounded-full" disabled={pending || !data || !!quotaReached(data.quota)} data-email-submit>
        {t(pending ? 'sending' : 'send')}
      </Button>
    </div>
  </div>;
  return <BottomSheet open onClose={close} title={t('title')} description={t('description', { doc: sheet.kind, number: document.number })} footer={footer}>
    {data && <DocumentEmailForm id={formId} prepare={data} prefill={sheet.target?.prefill ?? null} pending={pending} onSubmit={submit} />}
    {failed && <div role="alert" className="flex flex-col items-start gap-3 rounded-2xl border border-border bg-card p-5 text-sm" data-email-prepare-error>
      <p>{notIssued ? t('not_issued', { doc: sheet.kind }) : t('prepare_error')}</p>
      {!notIssued && <Button type="button" variant="outline" className="h-11 rounded-full" onClick={() => void prepare.refetch()}>{t('retry')}</Button>}
    </div>}
    {!data && !failed && <div className="flex flex-col gap-5" aria-busy>
      <Skeleton className="h-12 w-full rounded-2xl" />
      {[0, 1, 2].map((i) => <Skeleton key={i} className="h-11 w-full rounded-xl" />)}
      <Skeleton className="h-40 w-full rounded-xl" />
    </div>}
  </BottomSheet>;
}
