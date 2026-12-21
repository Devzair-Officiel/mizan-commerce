'use client';

import { useTranslations } from 'next-intl';
import { UpgradeSheet } from '@/components/subscription/UpgradeSheet';
import { ConfirmDialog } from '@/components/ui/dialog';
import { DocumentLinkCopiedSheet } from './DocumentLinkCopiedSheet';
import { DocumentLinkWhatsAppDialog } from './DocumentLinkWhatsAppDialog';
import type { DocumentShareState } from './useDocumentShare';
import type { RevokeLinksState } from './useRevokeLinks';

/**
 * Fenêtres du partage par lien : message WhatsApp, lien copié, carte de mise à niveau hors formule et,
 * depuis le menu du détail, confirmation de la désactivation des liens.
 */
export function DocumentShareLauncher({ share, revoke }: { share: DocumentShareState; revoke?: RevokeLinksState }) {
  const t = useTranslations('invoices.share');
  return <>
    {share.whatsapp && <DocumentLinkWhatsAppDialog kind={share.kind} link={share.whatsapp === 'loading' ? null : share.whatsapp}
      onClose={share.closeWhatsApp} />}
    {share.copied && <DocumentLinkCopiedSheet kind={share.kind} result={share.copied === 'loading' ? null : share.copied}
      onClose={share.closeCopied} />}
    <UpgradeSheet open={share.locked !== null} onClose={share.unlock} feature={share.kind === 'invoice' ? 'invoices' : 'quotes'}
      title={t(share.locked ?? 'whatsapp')} />
    {revoke && <ConfirmDialog open={revoke.confirming} onOpenChange={(open) => { if (!open) revoke.cancel(); }}
      title={t('revoke_title')} description={t('revoke_body', { doc: share.kind, count: revoke.count })}
      confirmLabel={t('revoke_confirm')} cancelLabel={t('revoke_keep')} variant="destructive" onConfirm={revoke.confirm} />}
  </>;
}
