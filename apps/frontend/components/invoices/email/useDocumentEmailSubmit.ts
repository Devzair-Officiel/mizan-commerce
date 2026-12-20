'use client';

import { useState } from 'react';
import { useTranslations } from 'next-intl';
import { useQueryClient } from '@tanstack/react-query';
import type { UseFormReturn } from 'react-hook-form';
import { DRAFT_KINDS } from '@/lib/hooks/useDocumentDrafts';
import { emailError, useSendDocumentEmail } from '@/lib/hooks/useDocumentEmails';
import { useFormatDateTime } from '@/lib/hooks/useFormat';
import { useOnce } from '@/lib/hooks/useOnce';
import { notify } from '@/lib/notify';
import type { DocumentEmailValues } from './useDocumentEmailForm';
import type { DocumentEmailSheetState } from './useDocumentEmailSheet';

/** Refus du serveur expliqués dans la feuille ; un 429 sans code vient de la limite par minute. */
const REFUSALS = ['email_quota_daily', 'email_quota_monthly', 'email_recipient_limit', 'email_new_account_limit'];
/** Refus qui ferment la feuille : document plus envoyable, ou envoi déjà enregistré avec une autre saisie. */
const CLOSING = ['not_issued', 'idempotency_key_reused'];
const FIELDS = ['to', 'reply_to', 'subject', 'message'] as const;

/** Refus affiché au-dessus des boutons : une attente (quota, limite) ou un envoi non confirmé (`waiting` faux). */
export interface EmailRefusal { message: string; waiting: boolean }

/**
 * Mise en file d'un envoi. La clé d'idempotence est tirée à l'ouverture de la feuille et resservie à chaque
 * nouvelle tentative : un refus (quota, saisie) ne crée aucun envoi, et une réponse perdue puis rejouée
 * à l'identique renvoie l'envoi déjà créé au lieu d'en créer un second.
 */
export function useDocumentEmailSubmit(sheet: DocumentEmailSheetState, documentId: string) {
  const t = useTranslations('invoices.email');
  const dateTime = useFormatDateTime();
  const qc = useQueryClient();
  const send = useSendDocumentEmail(sheet.kind, documentId);
  const [key] = useState(() => crypto.randomUUID());
  const [refusal, setRefusal] = useState<EmailRefusal | null>(null);
  const once = useOnce();

  const fail = (err: unknown, form: UseFormReturn<DocumentEmailValues>) => {
    const { status, code, limit, resetsAt, fields } = emailError(err);
    if (status === 403) return sheet.lock();
    const invalid = FIELDS.filter((field) => fields.includes(field));
    if (status === 400 && invalid.length) {
      invalid.forEach((field, i) => form.setError(field, { message: t('invalid', { field }) }, { shouldFocus: i === 0 }));
      return;
    }
    const known = code && [...REFUSALS, ...CLOSING].includes(code) ? code : status === 429 ? 'throttled' : 'other';
    const message = known === 'not_issued' ? t('not_issued', { doc: sheet.kind })
      : t('error', { code: known, limit: limit ?? 0, when: resetsAt ? dateTime(resetsAt) : '' });
    if (!CLOSING.includes(known)) return setRefusal({ message, waiting: known !== 'other' });
    notify.error(message);
    qc.invalidateQueries({ queryKey: DRAFT_KINDS[sheet.kind].keys.detail(documentId) });
    sheet.close();
  };

  const submit = (form: UseFormReturn<DocumentEmailValues>) => form.handleSubmit((values) => once(async () => {
    setRefusal(null);
    try {
      await send.mutateAsync({ input: values, key });
      notify.success(t('queued'));
      sheet.close();
    } catch (err) {
      fail(err, form);
    }
  }));

  return { submit, refusal, pending: send.isPending || send.isSuccess };
}
