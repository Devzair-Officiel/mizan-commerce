'use client';

import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { useTranslations } from 'next-intl';
import { Palette, Trash2 } from 'lucide-react';
import { DetailActionsMenu } from '@/components/detail/DetailActionsMenu';
import { TopBar } from '@/components/layout/TopBar';
import { ConfirmDialog } from '@/components/ui/dialog';
import { useBackOr } from '@/lib/hooks/useBackOr';
import { useFormatDate } from '@/lib/hooks/useFormat';
import { DRAFT_KINDS, useDeleteDraft, type DraftKind } from '@/lib/hooks/useDocumentDrafts';
import { useIsDesktop } from '@/lib/hooks/useMediaQuery';
import { notify } from '@/lib/notify';
import { customizeHref } from '@/lib/returnPath';
import type { SaveStatus } from './useDraftAutosave';

interface EditorHeaderProps {
  kind: DraftKind;
  /** Brouillon enregistré ; absent tant que rien n'est enregistré (rien à supprimer). */
  id: string | undefined;
  status: SaveStatus;
  savedAt: string | null;
  flush: () => Promise<string | null>;
  /** Enregistre la saisie et donne le chemin de retour à l'éditeur (« Personnaliser »). */
  saveForLeave: () => Promise<string | null>;
}

/**
 * En-tête : « Nouvelle facture » ou « Nouveau devis », état de l'enregistrement automatique, « ⋯ » avec
 * « Personnaliser » et la suppression du brouillon.
 */
export function EditorHeader({ kind, id, status, savedAt, flush, saveForLeave }: EditorHeaderProps) {
  const t = useTranslations('invoices.editor');
  const router = useRouter();
  const date = useFormatDate();
  const isDesktop = useIsDesktop();
  const { route } = DRAFT_KINDS[kind];
  const back = useBackOr(route);
  const [confirming, setConfirming] = useState(false);
  const { mutateAsync: remove, isPending } = useDeleteDraft(kind);
  const value = status === 'pending' || status === 'saving' ? 'saving' : status === 'error' || status === 'conflict' ? status : savedAt ? 'saved' : 'new';
  const subtitle = t('save_status', { value, time: savedAt ? date(savedAt, { hour: '2-digit', minute: '2-digit' }) : '', auto: isDesktop ? 'yes' : 'no' });

  const confirmDelete = async () => {
    if (!id) return;
    try {
      // Aucun enregistrement en attente ne doit viser le brouillon supprimé.
      await flush();
      await remove(id);
      setConfirming(false);
      notify.success(t('deleted'));
      router.replace(route);
    } catch {
      notify.error(t('delete_error'));
    }
  };

  const customize = () => void saveForLeave().then((path) => { if (path) router.push(customizeHref(path)); });
  const items = [{ key: 'customize', icon: Palette, label: t('customize', { doc: kind }), onSelect: customize }];
  const danger = id ? { key: 'delete', icon: Trash2, label: t('delete'), onSelect: () => setConfirming(true), destructive: true } : null;
  const menu = <DetailActionsMenu actions={{ items, danger }} variant={isDesktop ? 'menu' : 'sheet'} />;
  return <>
    <TopBar title={t('title', { doc: kind })} subtitle={subtitle} back backLabel={t('back', { doc: kind })} onBack={back} hideSearch action={menu} />
    <ConfirmDialog open={confirming} onOpenChange={(open) => { if (!open && !isPending) setConfirming(false); }}
      title={t('delete_title')} description={t('delete_body')} confirmLabel={t('delete')} cancelLabel={t('keep')}
      variant="destructive" onConfirm={confirmDelete} />
  </>;
}
