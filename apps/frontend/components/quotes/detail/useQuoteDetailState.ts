'use client';

import { useCallback, useState } from 'react';
import { useRouter } from 'next/navigation';
import { useTranslations } from 'next-intl';
import { draftError } from '@/lib/hooks/useDocumentDrafts';
import { usePlanGating } from '@/lib/hooks/usePlanGating';
import { useConvertQuote, useQuote, useUpdateQuoteStatus, type Quote } from '@/lib/hooks/useQuotes';
import { useOnce } from '@/lib/hooks/useOnce';
import { notify } from '@/lib/notify';
import { useDocumentEmailSheet } from '@/components/invoices/email/useDocumentEmailSheet';
import { useDocumentShare } from '@/components/invoices/share/useDocumentShare';
import { useRevokeLinks } from '@/components/invoices/share/useRevokeLinks';

export type QuoteSheet = 'accept' | 'decline' | null;
/** Gestes d'écriture d'un devis, réservés à Solo et au-delà. */
export type QuoteGesture = 'accept' | 'decline' | 'convert';

/**
 * Hors formule (boutique retombée en Découverte), le geste ouvre la carte de mise à niveau à sa place :
 * le devis reste consultable, le serveur refuserait l'écriture.
 */
function useQuoteLock() {
  const { can } = usePlanGating();
  const [locked, setLocked] = useState<QuoteGesture | null>(null);
  const guard = (gesture: QuoteGesture, run: () => void) => { if (can('quotes')) run(); else setLocked(gesture); };
  return { locked, unlock: () => setLocked(null), guard };
}

/**
 * Erreur traduite ; un 409 relit le devis. Expiré, ou encore « envoyé » (validité dépassée,
 * pas encore expiré par la tâche horaire) : le message de l'expiration.
 */
function useQuoteFailure(refetch: () => Promise<{ data?: Quote }>) {
  const t = useTranslations('quotes.errors');
  return useCallback(async (err: unknown) => {
    let { code } = draftError(err);
    if (code === 'invalid_status') {
      const status = (await refetch()).data?.status;
      if (status === 'expired' || status === 'sent') code = 'expired';
    }
    return { changed: code === 'invalid_status' || code === 'expired', message: t('message', { code: code ?? 'other' }) };
  }, [refetch, t]);
}

/** Devis affiché et ses gestes : accord, refus, conversion en facture (transitions idempotentes côté serveur). */
export function useQuoteDetailState(id: string) {
  const query = useQuote(id);
  const update = useUpdateQuoteStatus(id);
  const convert = useConvertQuote(id);
  const router = useRouter();
  const t = useTranslations('quotes');
  const [sheet, setSheet] = useState<QuoteSheet>(null);
  const once = useOnce();
  const failure = useQuoteFailure(query.refetch);
  const lock = useQuoteLock();
  /** Feuille « Envoyer par e-mail » ; sa propre carte de mise à niveau hors formule. */
  const email = useDocumentEmailSheet('quote');
  /** Partage par lien (WhatsApp, copie) et désactivation des liens ; un devis du détail est toujours envoyé. */
  const share = useDocumentShare('quote', id);
  const revoke = useRevokeLinks('quote', id, !!query.data && query.data.status !== 'draft');

  /** Signale l'échec ; le devis a changé : la feuille se ferme sur l'état relu (`null`), sinon le message. */
  const fail = async (err: unknown): Promise<string | null> => {
    const { changed, message } = await failure(err);
    notify.error(message);
    if (changed) setSheet(null);
    return changed ? null : message;
  };

  const accept = (name: string) => once(async () => {
    try {
      await update.mutateAsync({ status: 'accepted', accepted_name: name });
      setSheet(null);
      notify.success(t('accept.done'));
    } catch (err) { await fail(err); }
  });
  const decline = () => once(async () => {
    try {
      await update.mutateAsync({ status: 'declined' });
      setSheet(null);
      notify.success(t('decline.done'));
    } catch (err) {
      const message = await fail(err);
      if (message) throw new Error(message);
    }
  });
  const convertNow = () => once(async () => {
    try {
      const invoice = await convert.mutateAsync();
      notify.success(t('convert.done'));
      router.push(`/invoices/${invoice.id}/edit`);
    } catch (err) { await fail(err); }
  });

  const open = (next: Exclude<QuoteSheet, null>) => lock.guard(next, () => setSheet(next));
  const toInvoice = () => lock.guard('convert', () => void convertNow());

  // Conversion réussie : le bouton reste désactivé jusqu'à l'ouverture de l'éditeur de facture.
  const pending = update.isPending || convert.isPending || convert.isSuccess;
  return {
    quote: query.data, isLoading: query.isLoading, sheet, setSheet, open, pending, accept, decline, toInvoice,
    locked: lock.locked, unlock: lock.unlock, email, share, revoke,
  };
}
export type QuoteDetailState = ReturnType<typeof useQuoteDetailState>;
