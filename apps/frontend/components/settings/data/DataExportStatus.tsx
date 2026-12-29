import { useTranslations } from 'next-intl';
import { useFormatNumber, useFormatShopDate } from '@/lib/hooks/useFormat';
import type { DataExport } from '@/lib/hooks/useDataExport';

const MEGABYTE = 1_000_000;
const DATE_TIME: Intl.DateTimeFormatOptions = { dateStyle: 'medium', timeStyle: 'short' };

/** État de la dernière demande. Une archive incomplète le dit : rien ne manque en silence. */
export function DataExportStatus({ request }: { request: DataExport }) {
  const t = useTranslations('settings.data.export');
  const formatNumber = useFormatNumber();
  const formatDate = useFormatShopDate();
  const { status, missing_files: missing } = request;
  const preparing = status === 'pending' || status === 'running';

  function size(bytes: number) {
    const small = bytes < MEGABYTE;
    return formatNumber(small ? Math.max(1, bytes / 1000) : bytes / MEGABYTE, {
      style: 'unit', unit: small ? 'kilobyte' : 'megabyte', maximumFractionDigits: small ? 0 : 1,
    });
  }

  return (
    <div data-export-status={status} className="rounded-xl bg-muted px-4 py-3 text-sm">
      <p className="font-semibold text-foreground">{t(`status.${preparing ? 'preparing' : status}`)}</p>
      <p className="mt-1 text-muted-foreground">
        {status === 'completed'
          ? t('completed_hint', { size: size(request.size_bytes), date: formatDate(request.expires_at ?? '', DATE_TIME) })
          : t(`${preparing ? 'preparing' : status}_hint`, { date: formatDate(request.created_at, DATE_TIME) })}
      </p>
      {status === 'completed' && missing > 0 && (
        <p data-export-missing className="mt-2 font-medium text-amber-800 dark:text-amber-300">{t('missing_files', { count: missing })}</p>
      )}
    </div>
  );
}
