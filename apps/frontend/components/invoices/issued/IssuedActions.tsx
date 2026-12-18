'use client';

import { useTranslations } from 'next-intl';
import { Download, Mail, Share2 } from 'lucide-react';
import { Button } from '@/components/ui/button';
import type { IssuedActions as Actions } from './useIssuedActions';

const BUTTON = 'h-12 w-full rounded-full px-5 text-base font-semibold';

/**
 * Partager (téléphone : feuille de partage, PDF joint) ou télécharger (ordinateur), puis l'envoi par
 * e-mail, prêt mais grisé jusqu'à son ouverture. Tant que le PDF n'est pas préparé, les gestes attendent.
 */
export function IssuedActions({ actions }: { actions: Actions }) {
  const t = useTranslations('invoices.issued');
  const blocked = !actions.ready;
  return <div className="flex flex-col gap-3">
    {actions.failed
      ? <div role="alert" className="flex flex-wrap items-center gap-3 rounded-2xl border border-border bg-card p-4 text-sm">
        <p className="min-w-0 flex-1">{t('pdf_error')}</p>
        <button type="button" onClick={actions.retry} className="min-h-11 font-semibold text-primary">{t('retry')}</button>
      </div>
      : actions.preparing && <p role="status" className="text-center text-sm text-muted-foreground">{t('preparing')}</p>}
    {actions.canShare && <Button type="button" className={BUTTON} disabled={blocked} onClick={() => void actions.share()} data-issued-share>
      <Share2 aria-hidden size={18} />{t('share')}
    </Button>}
    <Button type="button" variant={actions.canShare ? 'outline' : 'default'} className={BUTTON} disabled={blocked} onClick={actions.download}
      data-issued-download>
      <Download aria-hidden size={18} />{t('download')}
    </Button>
    <Button type="button" variant="outline" className={BUTTON} disabled aria-describedby="issued-email-hint" data-issued-email>
      <Mail aria-hidden size={18} />{t('email')}
    </Button>
    <p id="issued-email-hint" className="text-center text-xs text-muted-foreground">{t('email_soon')}</p>
  </div>;
}
