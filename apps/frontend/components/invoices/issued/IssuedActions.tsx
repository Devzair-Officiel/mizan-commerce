'use client';

import { useTranslations } from 'next-intl';
import { Download, Link2, Mail, Share2 } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { WhatsAppIcon } from '@/components/orders/detail/constants';
import type { DocumentShareState } from '../share/useDocumentShare';
import type { IssuedActions as Actions } from './useIssuedActions';

const BUTTON = 'h-12 w-full rounded-full px-5 text-base font-semibold';
const DISCREET = 'h-11 rounded-full px-4 text-sm font-semibold';

/**
 * L'e-mail d'abord (bouton plein) ; puis WhatsApp (lien de partage dans un message à relire) et, sur
 * téléphone, partager le PDF (feuille de partage, fichier joint) ; enfin, discrets, télécharger et copier
 * le lien. Partager et télécharger attendent que le PDF soit préparé ; l'e-mail et le lien ne l'attendent
 * pas : le serveur produit lui-même le PDF.
 */
export function IssuedActions({ actions, share, onEmail }: { actions: Actions; share: DocumentShareState; onEmail: () => void }) {
  const t = useTranslations('invoices.issued');
  const blocked = !actions.ready;
  return <div className="flex flex-col gap-3" data-issued-actions>
    {actions.failed
      ? <div role="alert" className="flex flex-wrap items-center gap-3 rounded-2xl border border-border bg-card p-4 text-sm">
        <p className="min-w-0 flex-1">{t('pdf_error')}</p>
        <button type="button" onClick={actions.retry} className="min-h-11 font-semibold text-primary">{t('retry')}</button>
      </div>
      : actions.preparing && <p role="status" className="text-center text-sm text-muted-foreground">{t('preparing')}</p>}
    <Button type="button" className={BUTTON} onClick={onEmail} data-issued-email>
      <Mail aria-hidden size={18} />{t('email')}
    </Button>
    <Button type="button" variant="outline" className={BUTTON} disabled={share.pending} onClick={share.sendWhatsApp} data-issued-whatsapp>
      <WhatsAppIcon size={18} />{t('whatsapp')}
    </Button>
    {actions.canShare && <Button type="button" variant="outline" className={BUTTON} disabled={blocked} onClick={() => void actions.share()} data-issued-share>
      <Share2 aria-hidden size={18} />{t('share')}
    </Button>}
    <div className="flex flex-wrap justify-center gap-3">
      <Button type="button" variant="ghost" className={DISCREET} disabled={blocked} onClick={actions.download} data-issued-download>
        <Download aria-hidden size={16} />{t('download')}
      </Button>
      <Button type="button" variant="ghost" className={DISCREET} disabled={share.pending} onClick={share.copyLink} data-issued-copy-link>
        <Link2 aria-hidden size={16} />{t('copy_link')}
      </Button>
    </div>
  </div>;
}
