'use client';

import { useState } from 'react';
import { useTranslations } from 'next-intl';
import type { DraftKind } from '@/lib/hooks/useDocumentDrafts';
import { useDocumentLinkCount, useRevokeDocumentLinks } from '@/lib/hooks/useDocumentLinks';
import { notify } from '@/lib/notify';

/**
 * « Désactiver les liens partagés » du menu « ⋯ » : proposé seulement s'il reste un lien actif, après
 * confirmation. Permis quelle que soit la formule (une boutique repassée en Découverte coupe encore ses liens).
 */
export function useRevokeLinks(kind: DraftKind, id: string, enabled: boolean) {
  const t = useTranslations('invoices.share');
  const count = useDocumentLinkCount(kind, id, enabled);
  const revoke = useRevokeDocumentLinks(kind, id);
  const [confirming, setConfirming] = useState(false);

  // Rejet : la fenêtre de confirmation reste ouverte et affiche le message (seul endroit où il apparaît).
  const confirm = async (): Promise<void> => {
    try {
      const { revoked } = await revoke.mutateAsync();
      setConfirming(false);
      notify.success(t('revoke_done', { count: revoked }));
    } catch {
      throw new Error(t('revoke_error'));
    }
  };

  return {
    available: enabled && (count.data ?? 0) > 0, count: count.data ?? 0, confirming, pending: revoke.isPending,
    ask: () => setConfirming(true), cancel: () => { if (!revoke.isPending) setConfirming(false); }, confirm,
  };
}
export type RevokeLinksState = ReturnType<typeof useRevokeLinks>;
