'use client';

import { useTranslations } from 'next-intl';
import { Download } from 'lucide-react';
import { SettingsCard } from '@/components/settings/SettingsCard';
import { Button } from '@/components/ui/button';
import { isPreparing, useDataExport, useDownloadDataExport } from '@/lib/hooks/useDataExport';
import { notify } from '@/lib/notify';
import { DataExportDialog } from './DataExportDialog';
import { DataExportStatus } from './DataExportStatus';

interface DataExportCardProps {
  /** Fenêtre de demande, ouverte aussi depuis la suppression de la boutique. */
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

/** « Télécharger mes données » : contenu de l'archive, état de la dernière demande, actions. */
export function DataExportCard({ open, onOpenChange }: DataExportCardProps) {
  const t = useTranslations('settings.data.export');
  const { data: request, isPending, isError } = useDataExport();
  const download = useDownloadDataExport();
  const ready = request?.status === 'completed' ? request : null;

  async function startDownload(id: string) {
    try {
      // Pièce jointe : le navigateur télécharge sans quitter la page.
      window.location.assign((await download.mutateAsync(id)).url);
    } catch {
      notify.error(t('download_failed'));
    }
  }

  return (
    <SettingsCard icon={Download} title={t('title')}>
      <p className="text-sm text-foreground">{t('description')}</p>
      <p className="text-sm text-muted-foreground">{t('content_note')}</p>
      {isPending && <div className="h-16 animate-pulse rounded-xl bg-muted" />}
      {isError && request === undefined && <p role="alert" className="text-sm text-destructive">{t('load_failed')}</p>}
      <div role="status">{request && <DataExportStatus request={request} />}</div>
      {request !== undefined && !isPreparing(request) && (
        <div className="flex flex-col gap-2 sm:flex-row">
          {ready && (
            <Button type="button" onClick={() => startDownload(ready.id)} disabled={download.isPending} className="h-11 px-4">
              {t(download.isPending ? 'downloading' : 'download')}
            </Button>
          )}
          <Button type="button" variant={ready ? 'outline' : 'default'} onClick={() => onOpenChange(true)} className="h-11 px-4">
            {t(request ? 'request_again' : 'request')}
          </Button>
        </div>
      )}
      {open && <DataExportDialog replaces={!!ready} onClose={() => onOpenChange(false)} />}
    </SettingsCard>
  );
}
