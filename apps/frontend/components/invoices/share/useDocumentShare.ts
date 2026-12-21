'use client';

import { useState } from 'react';
import { useTranslations } from 'next-intl';
import type { DraftKind } from '@/lib/hooks/useDocumentDrafts';
import { documentLinkError, useCreateDocumentLink, type DocumentLink } from '@/lib/hooks/useDocumentLinks';
import { useOnce } from '@/lib/hooks/useOnce';
import { usePlanGating } from '@/lib/hooks/usePlanGating';
import { notify } from '@/lib/notify';

/** Gestes du partage, qui donnent leur titre à la carte de mise à niveau. */
export type ShareGesture = 'whatsapp' | 'copy';

/** Fenêtre ouverte dès le geste : `loading` jusqu'à la réponse du serveur, `null` si elle est fermée. */
export type Opened<T> = T | 'loading' | null;

/**
 * Copie lancée dans le geste, avant la réponse du serveur : Safari n'autorise le presse-papiers que
 * pendant le clic, et accepte un contenu encore attendu (`ClipboardItem` d'une promesse). Ailleurs,
 * `writeText` une fois le lien reçu. Faux si le navigateur refuse.
 */
async function copyWhenReady(url: Promise<string>): Promise<boolean> {
  try {
    if (typeof ClipboardItem !== 'undefined' && typeof navigator.clipboard?.write === 'function') {
      const blob = url.then((text) => new Blob([text], { type: 'text/plain' }));
      await navigator.clipboard.write([new ClipboardItem({ 'text/plain': blob })]);
    } else {
      await navigator.clipboard.writeText(await url);
    }
    return true;
  } catch {
    return false;
  }
}

/**
 * Partage par lien d'un document émis : « WhatsApp » crée un lien puis ouvre le message à relire ;
 * « Copier le lien » crée un lien et le copie (refus du presse-papiers : le lien s'affiche pour être
 * copié à la main). La fenêtre s'ouvre dès le geste et se remplit à la réponse ; refermée entre-temps,
 * elle ne se rouvre pas ; refus du serveur : refermée, message d'erreur. Hors formule (facture :
 * `invoices` ; devis : `quotes`), le geste ouvre la carte de mise à niveau. Un geste à la fois.
 */
export function useDocumentShare(kind: DraftKind, id: string) {
  const t = useTranslations('invoices.share');
  const { can } = usePlanGating();
  const create = useCreateDocumentLink(kind, id);
  const once = useOnce();
  const [whatsapp, setWhatsapp] = useState<Opened<DocumentLink>>(null);
  const [copied, setCopied] = useState<Opened<{ url: string; copied: boolean }>>(null);
  const [locked, setLocked] = useState<ShareGesture | null>(null);
  const allowed = can(kind === 'invoice' ? 'invoices' : 'quotes');
  // Trop de liens actifs : le message renvoie au menu « ⋯ » du détail, nommé selon le document.
  const fail = (err: unknown) => {
    const code = documentLinkError(err);
    notify.error(code === 'share_link_limit' ? t('limit', { doc: kind }) : t('error', { code }));
  };

  const sendWhatsApp = () => {
    if (!allowed) { setLocked('whatsapp'); return; }
    setWhatsapp('loading');
    void once(async () => {
      try {
        const link = await create.mutateAsync();
        setWhatsapp((open) => open && link);
      } catch (err) { setWhatsapp(null); fail(err); }
    });
  };

  const copyLink = () => {
    if (!allowed) { setLocked('copy'); return; }
    setCopied('loading');
    void once(async () => {
      const link = create.mutateAsync();
      const copying = copyWhenReady(link.then((created) => created.url));
      try {
        const { url } = await link;
        const result = { url, copied: await copying };
        setCopied((open) => open && result);
      } catch (err) { setCopied(null); fail(err); }
    });
  };

  return {
    kind, whatsapp, copied, locked, pending: create.isPending, sendWhatsApp, copyLink,
    closeWhatsApp: () => setWhatsapp(null), closeCopied: () => setCopied(null), unlock: () => setLocked(null),
  };
}
export type DocumentShareState = ReturnType<typeof useDocumentShare>;
