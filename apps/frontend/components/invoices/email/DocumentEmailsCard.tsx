'use client';

import { useState } from 'react';
import { useTranslations } from 'next-intl';
import { AlertTriangle, Clock, Loader2, Mail, MailCheck, XCircle, type LucideIcon } from 'lucide-react';
import { HEADER_LINK } from '@/components/form/fieldStyles';
import { SectionCard } from '@/components/ui/SectionCard';
import { ShowMoreList } from '@/components/ui/ShowMoreList';
import { Skeleton } from '@/components/ui/skeleton';
import { useDocumentEmails, type DocumentEmail } from '@/lib/hooks/useDocumentEmails';
import { useFormatDateTime } from '@/lib/hooks/useFormat';
import { cn } from '@/lib/utils';
import type { DocumentEmailSheetState } from './useDocumentEmailSheet';

/** 5 envois, puis 10 de plus par « Voir plus » (listes longues d'une fiche). */
const SHOWN = 5;
const MORE = 10;
type RowState = DocumentEmail['status'] | 'uncertain';
const STATUS: Record<RowState, { icon: LucideIcon; tone: string }> = {
  queued: { icon: Clock, tone: 'text-muted-foreground' },
  sending: { icon: Loader2, tone: 'text-muted-foreground' },
  // Remis au serveur d'envoi, sans preuve de réception : pas de coche de réussite, le libellé porte le sens.
  sent: { icon: MailCheck, tone: 'text-muted-foreground' },
  failed: { icon: XCircle, tone: 'text-red-700 dark:text-red-400' },
  uncertain: { icon: AlertTriangle, tone: 'text-amber-700 dark:text-amber-400' },
};

/** Un envoi : destinataire, statut, date (de transmission, sinon de demande) ; « Renvoyer » une fois terminé. */
function EmailRow({ email, onResend }: { email: DocumentEmail; onResend: () => void }) {
  const t = useTranslations('invoices.email.history');
  const dateTime = useFormatDateTime();
  // Resté en cours trop longtemps : le message a pu partir, rien ne permet de dire « échec ».
  const state: RowState = email.status === 'failed' && email.error_code === 'interrupted' ? 'uncertain' : email.status;
  const { icon: Icon, tone } = STATUS[state];
  const done = state !== 'queued' && state !== 'sending';
  return <li className="flex items-start gap-3 px-5 py-3.5" data-email-row={state}>
    <Icon size={18} aria-hidden className={cn('mt-0.5 shrink-0', tone, state === 'sending' && 'animate-spin')} />
    <div className="min-w-0 flex-1">
      <p className="truncate text-sm font-medium"><span dir="ltr">{email.to}</span></p>
      <p className={cn('text-[0.8125rem]', tone)}>{t('status', { status: state })}</p>
      <p className="text-xs text-muted-foreground">{dateTime(email.sent_at ?? email.created_at)}</p>
    </div>
    {done && <button type="button" onClick={onResend} data-email-resend
      className="-my-1.5 min-h-11 shrink-0 px-1 text-[0.8125rem] font-semibold text-primary hover:underline">{t('resend')}</button>}
  </li>;
}

/** Carte « Envois » d'une facture ou d'un devis : 5 derniers envois, puis « Voir plus » ; relue tant qu'un envoi est en cours. */
export function DocumentEmailsCard({ sheet, documentId }: { sheet: DocumentEmailSheetState; documentId: string }) {
  const t = useTranslations('invoices.email');
  const { data, isLoading, isError, refetch } = useDocumentEmails(sheet.kind, documentId);
  const [shown, setShown] = useState(SHOWN);
  const rows = data ?? [];
  const items = rows.slice(0, shown);
  const list = { items, count: rows.length, hasMore: items.length < rows.length, isFetchingMore: false, loadMore: () => setShown((n) => n + MORE) };
  // Lien de 32 px dans la bande : zone tactile étendue à 44 px sans changer son rendu.
  const send = <button type="button" onClick={() => sheet.open()} data-email-new
    className={`${HEADER_LINK} relative after:absolute after:-inset-1.5`}>{t('history.send')}</button>;
  return <SectionCard title={t('history.title')} description={t('history.description')} rightSlot={send}>
    <div data-email-history>
      {isLoading && <div className="flex flex-col gap-2.5 px-5 py-4"><Skeleton className="h-4 w-48" /><Skeleton className="h-4 w-32" /></div>}
      {/* Une relecture ratée garde la liste déjà lue : l'erreur ne s'affiche que sans données. */}
      {isError && !data && <div role="alert" className="flex flex-wrap items-center gap-3 px-5 py-4 text-sm" data-email-history-error>
        <p className="min-w-0 flex-1 text-muted-foreground">{t('history.error')}</p>
        <button type="button" onClick={() => void refetch()} className="min-h-11 font-semibold text-primary">{t('retry')}</button>
      </div>}
      {data && !rows.length && <div className="flex items-center gap-3 px-5 py-4" data-email-empty>
        <span className="grid size-10 shrink-0 place-items-center rounded-full bg-muted text-muted-foreground"><Mail size={18} aria-hidden /></span>
        <div className="min-w-0"><p className="text-sm font-medium">{t('history.empty')}</p><p className="text-xs text-muted-foreground">{t('history.empty_hint')}</p></div>
      </div>}
      {rows.length > 0 && <ShowMoreList list={list} kind="messages">
        <ul className="divide-y divide-border">
          {items.map((email) => <EmailRow key={email.id} email={email} onResend={() => sheet.open(email)} />)}
        </ul>
      </ShowMoreList>}
    </div>
  </SectionCard>;
}
