'use client';

import { useId, useState } from 'react';
import { useTranslations } from 'next-intl';
import { BottomSheet } from '@/components/ui/BottomSheet';
import { Button } from '@/components/ui/button';
import { WhatsAppIcon } from '@/components/orders/detail/constants';
import { isolateNumber } from '@/components/orders/OrderNumber';
import type { DraftKind } from '@/lib/hooks/useDocumentDrafts';
import type { DocumentLink } from '@/lib/hooks/useDocumentLinks';
import { formatInvoicePhone } from '@/lib/invoiceFormatting';
import { openWhatsApp } from '@/lib/whatsapp';

/**
 * Message du lien de partage, relu et modifiable, puis WhatsApp : vers le numéro de l'acheteur s'il est
 * connu, sinon WhatsApp demande le contact. Ouverte dès le geste : `link` vaut `null` (squelette) tant que
 * le lien se crée. Rien n'est enregistré ; le lien existe déjà, que le message parte ou non.
 */
export function DocumentLinkWhatsAppDialog({ kind, link, onClose }: { kind: DraftKind; link: DocumentLink | null; onClose: () => void }) {
  const t = useTranslations('invoices.share');
  const textareaId = useId();
  const [edited, setEdited] = useState<string | null>(null);
  const message = edited ?? link?.message ?? '';

  // Dans le geste : après un await, le navigateur mobile bloquerait la fenêtre.
  function handleSend() {
    if (!link) return;
    openWhatsApp(link.phone, message);
    onClose();
  }

  return (
    <BottomSheet open onClose={onClose} title={t('whatsapp')}>
      <div className="flex flex-col gap-4" data-share-whatsapp>
        {link ? <p className="text-xs text-muted-foreground">
          {link.phone ? t('to', { phone: isolateNumber(formatInvoicePhone(link.phone, '')) }) : t('no_phone')}
        </p> : <div className="h-4 w-2/3 animate-pulse rounded bg-muted" aria-busy />}
        <div className="flex flex-col gap-1.5">
          <label htmlFor={textareaId} className="text-xs font-medium text-muted-foreground">{t('message_label')}</label>
          {link ? <textarea id={textareaId} value={message} onChange={(e) => setEdited(e.target.value)} rows={8} dir="auto"
            className="w-full resize-none rounded-2xl border border-border bg-card px-4 py-3 text-sm text-foreground outline-none focus:border-primary focus:ring-1 focus:ring-primary/20"
            autoComplete="off" autoCorrect="off" spellCheck={false} />
            : <div className="h-48 animate-pulse rounded-2xl bg-muted" aria-busy />}
        </div>
        <p className="text-xs text-muted-foreground" data-share-help>{t('help', { doc: kind })}</p>
        <div className="flex flex-col gap-3 pt-1">
          <Button type="button" onClick={handleSend} disabled={!link || !message.trim()} className="h-12 w-full gap-2 rounded-full" data-share-open-whatsapp>
            <WhatsAppIcon size={16} />
            {t('open_whatsapp')}
          </Button>
          <Button type="button" variant="ghost" onClick={onClose} className="h-11 w-full rounded-full">{t('cancel')}</Button>
        </div>
      </div>
    </BottomSheet>
  );
}
