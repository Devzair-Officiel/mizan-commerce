'use client';

import { useTranslations } from 'next-intl';
import { Link2, Link2Off } from 'lucide-react';
import type { DetailAction } from '@/components/detail/types';
import { WhatsAppIcon } from '@/components/orders/detail/constants';
import type { DocumentShareState } from './useDocumentShare';
import type { RevokeLinksState } from './useRevokeLinks';

/**
 * Entrées du menu « ⋯ » d'un document émis : WhatsApp et copier le lien parmi les actions ; la
 * désactivation des liens (s'il en reste d'actifs) parmi les actions dangereuses, après le séparateur.
 */
export function useShareMenuItems(share: DocumentShareState, revoke: RevokeLinksState): { items: DetailAction[]; revoke: DetailAction | null } {
  const t = useTranslations('invoices.share');
  return {
    items: [
      { key: 'whatsapp', label: t('whatsapp'), icon: WhatsAppIcon, onSelect: share.sendWhatsApp, disabled: share.pending },
      { key: 'copy_link', label: t('copy'), icon: Link2, onSelect: share.copyLink, disabled: share.pending },
    ],
    revoke: revoke.available
      ? { key: 'revoke_links', label: t('revoke'), icon: Link2Off, destructive: true, onSelect: revoke.ask, disabled: revoke.pending }
      : null,
  };
}
