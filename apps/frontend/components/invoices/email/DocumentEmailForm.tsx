'use client';

import type { FormEventHandler } from 'react';
import { useTranslations } from 'next-intl';
import type { UseFormReturn } from 'react-hook-form';
import { FormField } from '@/components/form/FormField';
import { FIELD_CONTROL, FIELD_TEXTAREA } from '@/components/form/fieldStyles';
import type { DocumentEmailPrepare } from '@/lib/hooks/useDocumentEmails';
import { cn } from '@/lib/utils';
import { DocumentEmailQuota } from './DocumentEmailQuota';
import { SUBJECT_MAX, useDocumentEmailForm, type DocumentEmailValues } from './useDocumentEmailForm';
import type { DocumentEmailPrefill } from './useDocumentEmailSheet';

interface DocumentEmailFormProps {
  id: string;
  prepare: DocumentEmailPrepare;
  prefill: DocumentEmailPrefill | null;
  pending: boolean;
  onSubmit: (form: UseFormReturn<DocumentEmailValues>) => FormEventHandler<HTMLFormElement>;
}

/**
 * Champs de la feuille « Envoyer par e-mail » : quotas restants, destinataire, adresse de réponse, objet,
 * message, pied fixe en lecture seule (ajouté par le serveur, dans la langue du document), copie à soi.
 */
export function DocumentEmailForm({ id, prepare, prefill, pending, onSubmit }: DocumentEmailFormProps) {
  const t = useTranslations('invoices.email');
  const form = useDocumentEmailForm(prepare, prefill);
  const { register, formState: { errors } } = form;
  return <form id={id} onSubmit={onSubmit(form)} noValidate data-email-form>
    <fieldset disabled={pending} className="flex min-w-0 flex-col gap-5">
      <DocumentEmailQuota quota={prepare.quota} />
      <FormField label={t('to')} required error={errors.to?.message}>
        {(c) => <input {...c} {...register('to')} type="email" inputMode="email" autoComplete="off" dir="ltr" className={FIELD_CONTROL} />}
      </FormField>
      <FormField label={t('reply_to')} required help={t('reply_to_help')} error={errors.reply_to?.message}>
        {(c) => <input {...c} {...register('reply_to')} type="email" inputMode="email" autoComplete="email" dir="ltr" className={FIELD_CONTROL} />}
      </FormField>
      <FormField label={t('subject')} required error={errors.subject?.message}>
        {(c) => <input {...c} {...register('subject')} dir="auto" maxLength={SUBJECT_MAX} className={FIELD_CONTROL} />}
      </FormField>
      <FormField label={t('message')} help={t('message_help')} error={errors.message?.message}>
        {(c) => <textarea {...c} {...register('message')} dir="auto" rows={8} className={FIELD_TEXTAREA} />}
      </FormField>
      <FormField label={t('footer')} help={t('footer_help')}>
        {(c) => <output {...c} dir="auto" data-email-footer
          className={cn(FIELD_TEXTAREA, 'block min-h-0 resize-none whitespace-pre-wrap bg-muted text-[0.8125rem] text-muted-foreground')}>{prepare.footer}</output>}
      </FormField>
      <div className="flex flex-col gap-1">
        <label className="flex min-h-11 cursor-pointer items-center gap-3 text-sm font-medium">
          <input type="checkbox" {...register('copy_to_self')} className="size-5 shrink-0 accent-primary" data-email-copy />
          <span>{t('copy_to_self')}</span>
        </label>
        <p className="ps-8 text-xs text-muted-foreground">{t('copy_to_self_help')}</p>
      </div>
    </fieldset>
  </form>;
}
