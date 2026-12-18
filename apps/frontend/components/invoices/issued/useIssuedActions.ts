'use client';

import { useSyncExternalStore } from 'react';
import { useDocumentPdf } from '@/lib/hooks/useDocumentPdf';
import { useIsDesktop } from '@/lib/hooks/useMediaQuery';
import type { DraftKind } from '@/lib/hooks/useDocumentDrafts';
import { canShareFiles, isAbort, saveBlob } from '@/lib/shareFile';

/**
 * Gestes de l'écran « Facture émise » / « Devis envoyé » : partager le PDF (feuille de partage du
 * téléphone, fichier joint), le télécharger. Le PDF est préparé à l'ouverture ; tant qu'il ne l'est pas,
 * les deux gestes attendent. Feuille de partage refusée ou absente : le fichier est téléchargé.
 */
export function useIssuedActions(kind: DraftKind, id: string) {
  const pdf = useDocumentPdf(kind, id);
  // Partage de fichiers : mobiles ; sur ordinateur, téléchargement. Absent au rendu serveur (faux), lu ensuite.
  const sharable = useSyncExternalStore(() => () => {}, canShareFiles, () => false);
  const canShare = useIsDesktop() === false && sharable;
  const file = pdf.data ?? null;

  const download = () => { if (file) saveBlob(file); };

  const share = async (): Promise<void> => {
    if (!file) return;
    try {
      await navigator.share({ files: [file], title: file.name });
    } catch (error) {
      if (!isAbort(error)) saveBlob(file);
    }
  };

  return {
    ready: file !== null,
    preparing: pdf.isPending,
    failed: pdf.isError,
    retry: () => void pdf.refetch(),
    canShare,
    share,
    download,
  };
}

export type IssuedActions = ReturnType<typeof useIssuedActions>;
