'use client';

import { useTranslations } from 'next-intl';
import { Download, Mail, Share2 } from 'lucide-react';
import { Button } from '@/components/ui/button';
import type { IssuedActions as Actions } from './useIssuedActions';

const BUTTON = 'h-12 w-full rounded-full px-5 text-base font-semibold';

/**
 * L'e-mail d'abord, seul geste qui transmet le document au client (bouton plein) ; puis partager (téléphone :
 * feuille de partage, PDF joint) et télécharger, discret. Ces deux derniers attendent que le PDF soit
 * préparé ; l'e-mail ne l'attend pas : le serveur joint lui-même le PDF.
 */
export function IssuedActions({ actions, onEmail }: { actions: Actions; onEmail: () => void }) {
  const t = useTranslations('invoices.issued');
  const blocked = !actions.ready;
  return <div className="flex flex-col gap-3">
    {actions.failed
      ? <div role="alert" className="flex flex-wrap items-center gap-3 rounded-2xl border border-border bg-card p-4 text-sm">
        <p className="min-w-0 flex-1">{t('pdf_error')}</p>
        <button type="button" onClick={actions.retry} className="min-h-11 font-semibold text-primary">{t('retry')}</button>
      </div>
      : actions.preparing && <p role="status" className="text-center text-sm text-muted-foreground">{t('preparing')}</p>}
    <Button type="button" className={BUTTON} onClick={onEmail} data-issued-email>
      <Mail aria-hidden size={18} />{t('email')}
    </Button>
    {actions.canShare && <Button type="button" variant="outline" className={BUTTON} disabled={blocked} onClick={() => void actions.share()} data-issued-share>
      <Share2 aria-hidden size={18} />{t('share')}
    </Button>}
    <Button type="button" variant="ghost" className={BUTTON} disabled={blocked} onClick={actions.download} data-issued-download>
      <Download aria-hidden size={18} />{t('download')}
    </Button>
  </div>;
}
