'use client';

import { useState } from 'react';
import type { DraftKind } from '@/lib/hooks/useDocumentDrafts';
import type { DocumentEmail } from '@/lib/hooks/useDocumentEmails';
import { usePlanGating } from '@/lib/hooks/usePlanGating';

/** Valeurs reprises d'un envoi précédent (« Renvoyer ») ; le message, vidé après l'envoi, reste celui proposé. */
export type DocumentEmailPrefill = Pick<DocumentEmail, 'to' | 'reply_to' | 'subject' | 'copy_to_self'>;

/**
 * Ouverture de la feuille « Envoyer par e-mail ». Hors formule (facture : Solo ; devis : Solo pour l'envoi),
 * le geste ouvre la carte de mise à niveau à sa place, comme les autres gestes verrouillés ; un 403 du
 * serveur (formule retombée entre-temps) y mène aussi.
 */
export function useDocumentEmailSheet(kind: DraftKind) {
  const { can } = usePlanGating();
  const [target, setTarget] = useState<{ prefill: DocumentEmailPrefill | null } | null>(null);
  const [locked, setLocked] = useState(false);
  const open = (prefill: DocumentEmailPrefill | null = null) => {
    if (can(kind === 'invoice' ? 'invoices' : 'quotes')) setTarget({ prefill });
    else setLocked(true);
  };
  const lock = () => { setTarget(null); setLocked(true); };
  return { kind, target, locked, open, close: () => setTarget(null), lock, unlock: () => setLocked(false) };
}
export type DocumentEmailSheetState = ReturnType<typeof useDocumentEmailSheet>;
