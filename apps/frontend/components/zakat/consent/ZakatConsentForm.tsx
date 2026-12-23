'use client';

import Link from 'next/link';
import { zodResolver } from '@hookform/resolvers/zod';
import { useTranslations } from 'next-intl';
import { useForm, useWatch } from 'react-hook-form';
import { z } from 'zod';
import { Button } from '@/components/ui/button';
import { useGiveZakatConsent } from '@/lib/hooks/useZakat';
import { ConsentPendingCard } from './ConsentPendingCard';

const consentSchema = z.object({ accept: z.boolean(), reminder: z.boolean() });
type ConsentValues = z.infer<typeof consentSchema>;

const FACTS = ['what', 'who', 'use', 'withdraw_hint'] as const;
const CHECKBOX = 'mt-0.5 size-5 shrink-0 accent-primary';

/** Deux cases non cochées (référentiel § 1) : l'accord, obligatoire, et le rappel par e-mail, facultatif. */
export function ZakatConsentForm({ pending }: { pending: boolean }) {
  const t = useTranslations('zakat');
  const give = useGiveZakatConsent();
  const form = useForm<ConsentValues>({ resolver: zodResolver(consentSchema), defaultValues: { accept: false, reminder: false } });
  const accepted = useWatch({ control: form.control, name: 'accept' });
  const submit = form.handleSubmit(({ reminder }) => give.mutate({ reminder_email_enabled: reminder }));

  return (
    <div className="flex max-w-2xl flex-col gap-4">
      {pending && <ConsentPendingCard />}
      <form onSubmit={submit} className="flex flex-col gap-4 rounded-2xl border border-border bg-card p-5">
        <h2 className="text-base font-semibold text-foreground">{t('consent.title')}</h2>
        <p className="text-sm leading-normal text-foreground">{t('consent.lead')}</p>
        <ul className="flex list-disc flex-col gap-2 ps-5 text-sm leading-normal text-muted-foreground">
          {FACTS.map((key) => <li key={key}>{t(`consent.${key}`)}</li>)}
        </ul>
        <div className="flex flex-col gap-1 border-t border-border pt-4">
          <label className="flex min-h-11 cursor-pointer items-start gap-3 py-1 text-sm font-medium text-foreground">
            <input type="checkbox" {...form.register('accept')} className={CHECKBOX} data-zakat-consent />
            {t('consent.accept')}
          </label>
          <label className="flex min-h-11 cursor-pointer items-start gap-3 py-1 text-sm text-foreground">
            <input type="checkbox" {...form.register('reminder')} className={CHECKBOX} />
            <span>{t('settings.reminder')}<span className="block text-xs text-muted-foreground">{t('settings.reminder_help')}</span></span>
          </label>
        </div>
        <p className="text-xs text-muted-foreground">
          {t.rich('consent.policy', { link: (chunks) => <Link href="/confidentialite#zakat" className="font-medium text-primary underline-offset-4 hover:underline">{chunks}</Link> })}
        </p>
        {give.isError && <p role="alert" className="text-sm font-medium text-destructive">{t('consent.error')}</p>}
        <Button type="submit" disabled={!accepted || give.isPending} className="h-12 rounded-full px-6 sm:self-start">
          {give.isPending ? '…' : t('consent.submit')}
        </Button>
      </form>
    </div>
  );
}
