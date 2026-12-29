'use client';

import { useRef } from 'react';
import { useTranslations } from 'next-intl';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { useRequestDataExport } from '@/lib/hooks/useDataExport';
import { DataExportForm } from './DataExportForm';

interface DataExportDialogProps {
  /** Une archive est encore disponible : la nouvelle la remplace. */
  replaces: boolean;
  onClose: () => void;
}

/** Demande d'une archive : mot de passe redemandé, puis préparation en arrière-plan. */
export function DataExportDialog({ replaces, onClose }: DataExportDialogProps) {
  const t = useTranslations('settings.data.export');
  const inputRef = useRef<HTMLInputElement>(null);
  const request = useRequestDataExport();

  function handleOpenChange(next: boolean) {
    if (!next && !request.isPending) onClose();
  }

  async function submit(password: string) {
    await request.mutateAsync(password);
    onClose();
  }

  return (
    <Dialog open onOpenChange={handleOpenChange} disablePointerDismissal={request.isPending}>
      <DialogContent initialFocus={inputRef} className="max-h-[calc(100dvh-2rem)] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{t('dialog_title')}</DialogTitle>
          <DialogDescription>{t('dialog_description')}</DialogDescription>
        </DialogHeader>
        {replaces && <p data-export-replaces className="mt-3 text-sm font-medium text-foreground">{t('replaces')}</p>}
        <DataExportForm inputRef={inputRef} onCancel={() => handleOpenChange(false)} onSubmit={submit} />
      </DialogContent>
    </Dialog>
  );
}
