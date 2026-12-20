'use client';

import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { useTranslations } from 'next-intl';
import { z } from 'zod';
import type { DocumentEmailPrepare } from '@/lib/hooks/useDocumentEmails';
import type { DocumentEmailPrefill } from './useDocumentEmailSheet';

/** Bornes revérifiées par le serveur, qui reste la référence. Le schéma retire les espaces de bord. */
export const SUBJECT_MAX = 200;
export const MESSAGE_MAX = 5000;
const ADDRESS_MAX = 254;

function emailSchema(t: ReturnType<typeof useTranslations<'invoices.email'>>) {
  const address = (required: string) => z.string().trim().min(1, required)
    .max(ADDRESS_MAX, t('too_long', { max: ADDRESS_MAX })).email(t('email_invalid'));
  return z.object({
    to: address(t('to_required')),
    reply_to: address(t('reply_to_required')),
    subject: z.string().trim().min(1, t('subject_required')).max(SUBJECT_MAX, t('too_long', { max: SUBJECT_MAX })),
    message: z.string().max(MESSAGE_MAX, t('too_long', { max: MESSAGE_MAX })),
    copy_to_self: z.boolean(),
  });
}
export type DocumentEmailValues = z.infer<ReturnType<typeof emailSchema>>;

/**
 * Formulaire de la feuille, prérempli par le serveur (destinataire, adresse de réponse du compte, objet
 * et message dans la langue du document) ou par l'envoi repris ; copie à soi toujours décochée.
 */
export function useDocumentEmailForm(prepare: DocumentEmailPrepare, prefill: DocumentEmailPrefill | null) {
  const t = useTranslations('invoices.email');
  return useForm<DocumentEmailValues>({
    resolver: zodResolver(emailSchema(t)),
    defaultValues: {
      to: prefill?.to ?? prepare.to,
      reply_to: prefill?.reply_to || prepare.reply_to,
      subject: prefill?.subject || prepare.subject,
      message: prepare.message,
      copy_to_self: false,
    },
  });
}
